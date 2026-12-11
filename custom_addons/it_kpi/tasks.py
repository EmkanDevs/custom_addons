"""Task and project counts for the IT dashboard, from Task and Project.

Rules, all fixed here so the numbers are explainable:
- An IT task has an IT department, or is assigned (ToDo) to someone in the IT
  team. The department is empty on most tasks today, so the assignee rule
  keeps the tab useful until people fill it in.
- Group tasks (parents) and templates are left out, so work is not counted twice.
- Started on is the planned start date, else the creation date.
- Done on is only set for Completed tasks: the completed date, else the actual
  end date, else the last change.
- A task belongs to everyone assigned to it. Open means not Completed or Cancelled.
SQL fragments are fixed strings. User input only travels as query parameters.
"""
import frappe

from custom_addons.it_kpi import company, search as text_search
from custom_addons.it_kpi.scope import full_names, it_departments, it_team, users_in_scope

STARTED_IN = "x.start_on >= %(from_date)s AND x.start_on <= %(to_date)s"
DONE_IN = "x.done_on >= %(from_date)s AND x.done_on <= %(to_date)s"
IS_OPEN = "x.status NOT IN ('Completed', 'Cancelled')"
IS_OVERDUE = f"({IS_OPEN} AND x.exp_end_date < CURDATE())"
STANDALONE = "(x.project IS NULL OR x.project = '')"
ASSIGNED_TO = """
	INNER JOIN `tabToDo` td ON td.reference_type = 'Task'
		AND td.reference_name = x.name AND td.status != 'Cancelled'
"""

# One row per IT task with its dates worked out.
BASE = """
	SELECT t.name, t.subject, t.project, t.status, t.priority, t.exp_end_date, t.progress, NULLIF(t.branch, '') AS company,
		COALESCE(t.exp_start_date, DATE(t.creation)) AS start_on,
		CASE WHEN t.status = 'Completed'
			THEN COALESCE(t.completed_on, t.act_end_date, DATE(t.modified)) END AS done_on
	FROM `tabTask` t
	WHERE t.is_group = 0 AND t.status != 'Template'
		AND (t.department IN %(departments)s OR EXISTS (
			SELECT 1 FROM `tabToDo` a WHERE a.reference_type = 'Task'
				AND a.reference_name = t.name AND a.status != 'Cancelled'
				AND a.allocated_to IN %(team)s))
"""


# What a typed word is looked for in. @P@ is where the word goes.
SEARCH_COLUMNS = [
	"x.name LIKE @P@", "x.subject LIKE @P@", "x.project LIKE @P@", "x.status LIKE @P@", "x.priority LIKE @P@", "x.company LIKE @P@",
	text_search.assignee_predicate("Task", "x.name"),
]
PROJECT_SEARCH_COLUMNS = ["p.name LIKE @P@", "p.project_name LIKE @P@", "p.status LIKE @P@"]


class Tasks:
	def __init__(self, ctx):
		self.users = users_in_scope(ctx)
		self.picked = ctx["filters"].get("it_user")
		self.filters = ctx["filters"]
		self.params = {
			**company.params(ctx["filters"]),
			"from_date": ctx["filters"].from_date,
			"to_date": ctx["filters"].to_date,
			"departments": it_departments(),
			"team": tuple(it_team()) or ("",),
			"users": tuple(self.users) or ("",),
		}
		if ctx["filters"].get("project"):
			self.params["project"] = ctx["filters"]["project"]

	def overview(self):
		"""Cards and the status split."""
		return {"cards": self._cards(), "statuses": self._statuses()}

	def per_user(self):
		"""Map user id to their counts. Used by the dashboard table."""
		rows = frappe.db.sql(
			f"""
			SELECT td.allocated_to AS user,
				SUM({STARTED_IN}) AS assigned,
				SUM({DONE_IN}) AS done,
				SUM({IS_OPEN}) AS open_now,
				SUM({IS_OVERDUE}) AS overdue
			FROM ({BASE}) x {ASSIGNED_TO}
			WHERE td.allocated_to IN %(users)s AND {self.project_sql()} AND {self.company_sql()}
			GROUP BY td.allocated_to
			""",
			self.params,
			as_dict=True,
		)
		return {r["user"]: self._clean(r) for r in rows}

	def done_daily(self):
		"""Map date string to the number of tasks completed that day."""
		rows = frappe.db.sql(
			f"""
			SELECT x.done_on, COUNT(*)
			FROM ({BASE}) x
			WHERE {self.scope_sql()} AND {DONE_IN}
			GROUP BY x.done_on
			""",
			self.params,
		)
		return {str(day): count for day, count in rows}

	def places_by_user(self):
		"""Map user id to the projects of the tasks assigned to them in the period."""
		rows = frappe.db.sql(
			f"""
			SELECT DISTINCT td.allocated_to, x.project
			FROM ({BASE}) x {ASSIGNED_TO}
			WHERE td.allocated_to IN %(users)s AND {self.project_sql()} AND {self.company_sql()} AND {STARTED_IN} AND x.project IS NOT NULL AND x.project != ''
			""",
			self.params,
		)
		places = {}
		for user, project in rows:
			places.setdefault(user, set()).add(project)
		return {user: sorted(values) for user, values in places.items()}

	def rows(self, kind="all", scope="started", limit=10, offset=0, status=None, search=None):
		"""One page of tasks. kind: all, project or standalone. scope: started, done, open or overdue.
		status narrows to one task status. `search` narrows it by typed words."""
		where, params = self._row_filter(kind, scope, status)
		where += " AND " + text_search.clause(search, SEARCH_COLUMNS, params)
		total = frappe.db.sql(f"SELECT COUNT(*) FROM ({BASE}) x WHERE {where}", params)[0][0]
		rows = frappe.db.sql(
			f"""
			SELECT x.name, x.subject, x.project, x.company, x.status, x.priority, x.progress,
				x.start_on, x.exp_end_date, x.done_on,
				(SELECT GROUP_CONCAT(td.allocated_to) FROM `tabToDo` td
					WHERE td.reference_type = 'Task' AND td.reference_name = x.name
						AND td.status != 'Cancelled') AS assignees,
				{IS_OVERDUE} AS overdue
			FROM ({BASE}) x
			WHERE {where}
			ORDER BY x.start_on DESC, x.name
			LIMIT %(offset)s, %(limit)s
			""",
			{**params, "limit": limit, "offset": offset},
			as_dict=True,
		)
		self._tidy_rows(rows)
		return {"total": total, "rows": rows}

	def projects(self, limit=10, offset=0, search=None):
		"""Projects that hold IT tasks, or belong to an IT department. Not limited to the period."""
		params = dict(self.params)
		where = "it.project IS NOT NULL" if self.picked else (
			"(it.project IS NOT NULL OR p.department IN %(departments)s)"
		)
		if "project" in self.params:
			where += " AND p.name = %(project)s"
		where += " AND " + text_search.clause(search, PROJECT_SEARCH_COLUMNS, params)
		source = f"""
			FROM `tabProject` p
			LEFT JOIN (
				SELECT x.project, COUNT(*) AS tasks, SUM(x.status = 'Completed') AS done
				FROM ({BASE}) x
				WHERE x.project IS NOT NULL AND x.project != '' AND {self.scope_sql()}
				GROUP BY x.project
			) it ON it.project = p.name
			WHERE {where}
		"""
		total = frappe.db.sql(f"SELECT COUNT(*) {source}", params)[0][0]
		rows = frappe.db.sql(
			f"""
			SELECT p.name, p.project_name, p.status, p.percent_complete,
				p.expected_start_date, p.expected_end_date,
				COALESCE(it.tasks, 0) AS tasks, COALESCE(it.done, 0) AS done
			{source}
			ORDER BY p.expected_end_date IS NULL, p.expected_end_date, p.name
			LIMIT %(offset)s, %(limit)s
			""",
			{**params, "limit": limit, "offset": offset},
			as_dict=True,
		)
		for r in rows:
			r["tasks"], r["done"] = int(r["tasks"]), int(r["done"])
			r["percent_complete"] = round(float(r["percent_complete"] or 0))
			for key in ("expected_start_date", "expected_end_date"):
				r[key] = str(r[key]) if r[key] else None
		return {"total": total, "rows": rows}

	def _cards(self):
		row = frappe.db.sql(
			f"""
			SELECT SUM({STARTED_IN}) AS started, SUM({DONE_IN}) AS done,
				SUM({IS_OPEN}) AS open_now, SUM({IS_OVERDUE}) AS overdue,
				SUM({STANDALONE} AND {STARTED_IN}) AS standalone,
				AVG(CASE WHEN {DONE_IN} THEN DATEDIFF(x.done_on, x.start_on) END) AS avg_days
			FROM ({BASE}) x
			WHERE {self.scope_sql()}
			""",
			self.params,
			as_dict=True,
		)[0]
		return self._clean(row)

	def _statuses(self):
		rows = frappe.db.sql(
			f"""
			SELECT x.status, COUNT(*) AS tasks
			FROM ({BASE}) x
			WHERE {self.scope_sql()} AND {STARTED_IN}
			GROUP BY x.status
			ORDER BY tasks DESC
			""",
			self.params,
			as_dict=True,
		)
		return [[r["status"], int(r["tasks"])] for r in rows]

	def _row_filter(self, kind, scope, status):
		period = {"done": DONE_IN, "open": IS_OPEN, "overdue": IS_OVERDUE}.get(scope, STARTED_IN)
		clauses, params = [self.scope_sql(), period], dict(self.params)
		if kind == "standalone":
			clauses.append(STANDALONE)
		elif kind == "project":
			clauses.append(f"NOT {STANDALONE}")
		if status:
			clauses.append("x.status = %(status)s")
			params["status"] = status
		return " AND ".join(clauses), params

	# With one person picked the page shows only their tasks, else all IT tasks. A project and the company scope narrow both.
	def project_sql(self):
		return "x.project = %(project)s" if "project" in self.params else "1=1"

	def scope_sql(self):
		return f"({self.who_sql()} AND {self.company_sql()})"

	def who_sql(self):
		if not self.picked:
			return f"({self.project_sql()})"
		return f"""({self.project_sql()} AND EXISTS (SELECT 1 FROM `tabToDo` td WHERE td.reference_type = 'Task'
			AND td.reference_name = x.name AND td.status != 'Cancelled' AND td.allocated_to IN %(users)s))"""

	def company_sql(self):
		return company.condition("x.company", self.filters)

	def by_company(self):
		"""Map company to its counts. Ignores the scope switch, so every company stays visible."""
		rows = frappe.db.sql(
			f"""
			SELECT x.company, SUM({STARTED_IN}) AS started, SUM({DONE_IN}) AS done,
				SUM({IS_OPEN}) AS open_now, SUM({IS_OVERDUE}) AS overdue
			FROM ({BASE}) x
			WHERE x.company IS NOT NULL AND {self.who_sql()}
			GROUP BY x.company
			""",
			self.params,
			as_dict=True,
		)
		return {r["company"]: self._clean({k: v for k, v in r.items() if k != "company"}) for r in rows}

	def company_names(self):
		return frappe.db.sql_list(
			f"SELECT DISTINCT x.company FROM ({BASE}) x WHERE x.company IS NOT NULL", self.params
		)

	def _tidy_rows(self, rows):
		people = {u for r in rows for u in (r["assignees"] or "").split(",") if u}
		names = full_names(people)
		for r in rows:
			users = [u for u in (r["assignees"] or "").split(",") if u]
			r["assignees"] = ", ".join(names[u] for u in users)
			r["overdue"] = bool(r["overdue"])
			r["progress"] = 100 if r["status"] == "Completed" else round(float(r["progress"] or 0))
			for key in ("start_on", "exp_end_date", "done_on"):
				r[key] = str(r[key]) if r[key] else None

	@staticmethod
	def _clean(row):
		"""SQL sums come back as Decimal or None. Make them plain numbers."""
		out = {}
		for key, value in row.items():
			if key == "avg_days":
				out[key] = round(float(value), 1) if value is not None else None
			elif key in ("user", "company"):
				out[key] = value
			else:
				out[key] = int(value or 0)
		return out
