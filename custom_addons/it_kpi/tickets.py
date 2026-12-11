"""Ticket counts for the IT dashboard, from Helpdesk Request.

Rules, all fixed here so the numbers are explainable:
- A ticket is an IT ticket when its Service Group belongs to an IT department.
- Raised on is the requested date, else the creation time.
- Closed on is the stored close date, else the time of the "Closed" step in the
  workflow history. Only tickets now in the Closed state have one.
- A ticket belongs to everyone assigned to it (ToDo). A ticket with two
  assignees counts for both. The closer is not used, since managers close
  most tickets on behalf of the assignee.
SQL fragments are fixed strings. User input only travels as query parameters.
"""
import frappe

from custom_addons.it_kpi import company, search as text_search
from custom_addons.it_kpi.scope import full_names, it_departments, users_in_scope

NOT_SET = "Not set"
RAISED_IN = "x.raised_on >= %(from_date)s AND x.raised_on < DATE_ADD(%(to_date)s, INTERVAL 1 DAY)"
CLOSED_IN = "x.closed_on >= %(from_date)s AND x.closed_on < DATE_ADD(%(to_date)s, INTERVAL 1 DAY)"
IS_OPEN = "x.workflow_state != 'Closed'"
ASSIGNED_TO = """
	INNER JOIN `tabToDo` td ON td.reference_type = 'Helpdesk Request'
		AND td.reference_name = x.name AND td.status != 'Cancelled'
"""

# One row per IT ticket with its dates worked out.
BASE = f"""
	SELECT t.name, t.workflow_state, t.custom_employee_name AS requester,
		sg.name AS service_group,
		COALESCE(NULLIF(d.service_name, ''), '{NOT_SET}') AS service_type,
		t.project AS project, NULLIF(e.branch, '') AS company,
		COALESCE(t.custom_requested_on, t.creation) AS raised_on,
		t.custom_closed_ticket_date AS stored_closed_on,
		CASE WHEN t.workflow_state = 'Closed' THEN COALESCE(
			t.custom_closed_ticket_date,
			(SELECT MAX(s.modification_time) FROM `tabState Change Items` s
				WHERE s.parent = t.name AND s.parenttype = 'Helpdesk Request'
					AND s.workflow_state = 'Closed')
		) END AS closed_on
	FROM `tabHelpdesk Request` t
	INNER JOIN `tabService Group` sg ON sg.name = t.custom_service_group
		AND sg.department IN %(departments)s
	LEFT JOIN `tabDepartment Service List` d ON d.name = t.custom_type_of_service
	LEFT JOIN `tabEmployee` e ON e.name = t.employee_id
	WHERE t.docstatus < 2
"""


# What a typed word is looked for in. @P@ is where the word goes.
SEARCH_COLUMNS = [
	"x.name LIKE @P@", "x.requester LIKE @P@", "x.service_group LIKE @P@", "x.service_type LIKE @P@",
	"x.workflow_state LIKE @P@", "x.company LIKE @P@", text_search.assignee_predicate("Helpdesk Request", "x.name"),
]


class Tickets:
	def __init__(self, ctx):
		self.users = users_in_scope(ctx)
		self.picked = ctx["filters"].get("it_user")
		self.filters = ctx["filters"]
		self.params = {
			"from_date": ctx["filters"].from_date,
			"to_date": ctx["filters"].to_date,
			"departments": it_departments(),
			"users": tuple(self.users) or ("",),
			**company.params(ctx["filters"]),
		}
		if ctx["filters"].get("project"):
			self.params["project"] = ctx["filters"]["project"]

	def overview(self):
		"""Cards and one row per service group and type."""
		return {"cards": self._cards(), "services": self._services()}

	def per_user(self):
		"""Map user id to their counts. Used by the dashboard table."""
		rows = frappe.db.sql(
			f"""
			SELECT td.allocated_to AS user,
				SUM({RAISED_IN}) AS assigned,
				SUM({CLOSED_IN}) AS closed,
				SUM({IS_OPEN}) AS open_now,
				AVG(CASE WHEN {CLOSED_IN} THEN TIMESTAMPDIFF(HOUR, x.raised_on, x.closed_on) END) / 24 AS avg_days
			FROM ({BASE}) x {ASSIGNED_TO}
			WHERE td.allocated_to IN %(users)s AND {self.project_sql()} AND {self.company_sql()}
			GROUP BY td.allocated_to
			""",
			self.params,
			as_dict=True,
		)
		return {r["user"]: self._clean(r) for r in rows}

	def daily(self):
		"""Daily counts: {"raised": {date: n}, "closed": {date: n}}."""
		return {
			"raised": self._per_day("raised_on", RAISED_IN),
			"closed": self._per_day("closed_on", CLOSED_IN),
		}

	def rows(self, group=None, type=None, scope="raised", limit=10, offset=0, search=None):
		"""One page of tickets. scope is "raised", "closed" or "open". `search` narrows it by typed words."""
		where, params = self._row_filter(group, type, scope)
		where += " AND " + text_search.clause(search, SEARCH_COLUMNS, params)
		total = frappe.db.sql(f"SELECT COUNT(*) FROM ({BASE}) x WHERE {where}", params)[0][0]
		rows = frappe.db.sql(
			f"""
			SELECT x.name, x.workflow_state AS status, x.requester, x.company, x.service_group,
				x.service_type, x.raised_on, x.closed_on,
				TIMESTAMPDIFF(HOUR, x.raised_on, x.closed_on) / 24 AS days_to_close,
				(SELECT GROUP_CONCAT(td.allocated_to) FROM `tabToDo` td
					WHERE td.reference_type = 'Helpdesk Request' AND td.reference_name = x.name
						AND td.status != 'Cancelled') AS assignees
			FROM ({BASE}) x
			WHERE {where}
			ORDER BY x.raised_on DESC, x.name
			LIMIT %(offset)s, %(limit)s
			""",
			{**params, "limit": limit, "offset": offset},
			as_dict=True,
		)
		self._tidy_rows(rows)
		return {"total": total, "rows": rows}

	def _per_day(self, column, in_period):
		rows = frappe.db.sql(
			f"""
			SELECT DATE(x.{column}), COUNT(*)
			FROM ({BASE}) x
			WHERE {self.scope_sql()} AND {in_period}
			GROUP BY DATE(x.{column})
			""",
			self.params,
		)
		return {str(day): count for day, count in rows}

	def _cards(self):
		row = frappe.db.sql(
			f"""
			SELECT SUM({RAISED_IN}) AS raised, SUM({CLOSED_IN}) AS closed, SUM({IS_OPEN}) AS open_now,
				AVG(CASE WHEN {CLOSED_IN} THEN TIMESTAMPDIFF(HOUR, x.raised_on, x.closed_on) END) / 24 AS avg_days
			FROM ({BASE}) x
			WHERE {self.scope_sql()}
			""",
			self.params,
			as_dict=True,
		)[0]
		return self._clean(row)

	def _services(self):
		rows = frappe.db.sql(
			f"""
			SELECT x.service_group, x.service_type,
				SUM({RAISED_IN}) AS raised, SUM({CLOSED_IN}) AS closed, SUM({IS_OPEN}) AS open_now
			FROM ({BASE}) x
			WHERE {self.scope_sql()}
			GROUP BY x.service_group, x.service_type
			ORDER BY raised DESC, x.service_group, x.service_type
			""",
			self.params,
			as_dict=True,
		)
		return [self._clean(r) for r in rows]

	def _row_filter(self, group, type, scope):
		clauses, params = [self.scope_sql()], dict(self.params)
		clauses.append({"closed": CLOSED_IN, "open": IS_OPEN}.get(scope, RAISED_IN))
		if group:
			clauses.append("x.service_group = %(group)s")
			params["group"] = group
		if type:
			clauses.append("x.service_type = %(type)s")
			params["type"] = type
		return " AND ".join(clauses), params

	def project_sql(self):
		return "x.project = %(project)s" if "project" in self.params else "1=1"

	# With one person picked the page shows only their tickets, else all IT tickets. A project and the company scope narrow both.
	def scope_sql(self):
		return f"({self.who_sql()} AND {self.company_sql()})"

	def who_sql(self):
		if not self.picked:
			return f"({self.project_sql()})"
		return f"""({self.project_sql()} AND EXISTS (SELECT 1 FROM `tabToDo` td WHERE td.reference_type = 'Helpdesk Request'
			AND td.reference_name = x.name AND td.status != 'Cancelled' AND td.allocated_to IN %(users)s))"""

	def company_sql(self):
		return company.condition("x.company", self.filters)

	def by_company(self):
		"""Map company to its counts. Ignores the scope switch, so every company stays visible."""
		rows = frappe.db.sql(
			f"""
			SELECT x.company, SUM({RAISED_IN}) AS raised, SUM({CLOSED_IN}) AS closed, SUM({IS_OPEN}) AS open_now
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
			r["raised_on"] = str(r["raised_on"])
			r["closed_on"] = str(r["closed_on"]) if r["closed_on"] else None
			days = r["days_to_close"]
			r["days_to_close"] = round(float(days), 1) if days is not None else None

	@staticmethod
	def _clean(row):
		"""SQL sums come back as Decimal or None. Make them plain numbers."""
		out = {}
		for key, value in row.items():
			if key == "avg_days":
				out[key] = round(float(value), 1) if value is not None else None
			elif key in ("service_group", "service_type", "user", "company"):
				out[key] = value
			else:
				out[key] = int(value or 0)
		return out
