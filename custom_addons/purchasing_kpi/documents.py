"""Counts, amounts and record lists for one document type (see sources.py).

Rules, all fixed here so the numbers are explainable:
- A document belongs to the user who created it (owner). Material Requests are the exception: other departments
  raise them, so they are not tied to a buyer and follow the period and project only.
- It counts in the period of its date (posting date, or creation date for types that have none).
- Cancelled documents are left out of every number. Needs Attention lists them.
- A type that cannot be submitted counts every record as final, so it never shows drafts.
SQL fragments are fixed strings. User input only travels as query parameters.
"""
import frappe

from custom_addons.it_kpi import search as text_search
from custom_addons.purchasing_kpi import projects, sources
from custom_addons.purchasing_kpi.scope import full_names, users_in_scope

IN_PERIOD = "x.posting_date BETWEEN %(from_date)s AND %(to_date)s"
STATUS_SQL = {"all": "x.docstatus < 2", "submitted": "x.docstatus = 1", "draft": "x.docstatus = 0"}
# Time from creation to the last save of a submitted document. Frappe keeps no submit time, so this is the closest
# honest measure: a later edit of a submitted document moves it.
TURN_SQL = "SUM(CASE WHEN x.docstatus = 1 THEN GREATEST(TIMESTAMPDIFF(SECOND, x.creation, x.modified), 0) END)"
SECONDS_PER_DAY = 86400
MAX_GROUPS = 400
NUMBER_KEYS = ("amount", "qty", "outstanding")


class Documents:
	def __init__(self, ctx, source):
		self.source = source
		self.picked = ctx["filters"].get("buyer")
		self.params = {
			"from_date": ctx["filters"].from_date,
			"to_date": ctx["filters"].to_date,
			"users": tuple(users_in_scope(ctx)) or ("",),
		}
		if ctx["filters"].get("project"):
			self.params["project"] = ctx["filters"].project

	def overview(self):
		"""Cards, the By tables and the By Project table."""
		return {
			"cards": self.cards(),
			"breakdowns": {b.key: self._breakdown(b) for b in self.source.breakdowns},
			"by_project": self._by_project() if self.source.has_project else [],
		}

	def cards(self):
		row = frappe.db.sql(
			f"""
			SELECT COUNT(*) AS docs, SUM(x.docstatus = 1) AS submitted, SUM(x.docstatus = 0) AS drafts,
				SUM(x.amount) AS amount, SUM(x.qty) AS qty, {TURN_SQL} AS turn_seconds
			FROM ({self.source.base}) x
			WHERE {self.scope_sql()} AND {STATUS_SQL["all"]}
			""",
			self.params,
			as_dict=True,
		)[0]
		return self._with_days(self._clean(row))

	def per_user(self):
		"""Map user id to their documents, drafts, amount and quantity. Empty for a type not tied to a person."""
		if not self.source.attributed:
			return {}
		rows = frappe.db.sql(
			f"""
			SELECT x.owner AS user, COUNT(*) AS docs, SUM(x.docstatus = 0) AS drafts, SUM(x.amount) AS amount,
				SUM(x.qty) AS qty, SUM(x.docstatus = 1) AS submitted, {TURN_SQL} AS turn_seconds
			FROM ({self.source.base}) x
			WHERE {self.scope_sql()} AND {STATUS_SQL["all"]}
			GROUP BY x.owner
			""",
			self.params,
			as_dict=True,
		)
		return {r["user"]: self._clean({k: v for k, v in r.items() if k != "user"}) for r in rows}

	def daily(self):
		"""Map date to [documents, amount]."""
		rows = frappe.db.sql(
			f"""
			SELECT x.posting_date, COUNT(*), SUM(x.amount)
			FROM ({self.source.base}) x
			WHERE {self.scope_sql()} AND {STATUS_SQL["all"]}
			GROUP BY x.posting_date
			""",
			self.params,
		)
		return {str(day): [count, round(float(amount or 0), 2)] for day, count, amount in rows}

	def rows(self, status="all", by_key=None, by_value=None, proj=None, limit=10, offset=0, search=None):
		"""One page of documents. `by_key` and `by_value` narrow to one value of a By table, `proj` to a project.
		`search` narrows by typed words."""
		where, params = self._row_filter(status, by_key, by_value, proj)
		where += " AND " + text_search.clause(search, self._search_columns(), params)
		total = frappe.db.sql(f"SELECT COUNT(*) FROM ({self.source.base}) x WHERE {where}", params)[0][0]
		rows = frappe.db.sql(
			f"""
			SELECT x.*
			FROM ({self.source.base}) x
			WHERE {where}
			ORDER BY x.posting_date DESC, x.creation DESC, x.name
			LIMIT %(offset)s, %(limit)s
			""",
			{**params, "limit": limit, "offset": offset},
			as_dict=True,
		)
		self._tidy_rows(rows)
		return {"total": total, "rows": rows}

	def scope_sql(self):
		"""Period, the users in scope and the project filter. A type not tied to a person ignores the users."""
		owner = "x.owner IN %(users)s AND " if self.source.attributed else ""
		return f"({IN_PERIOD} AND {owner}{self._project_sql()})"

	def _project_sql(self):
		if "project" not in self.params:
			return "1 = 1"
		# A type with no project can never belong to the chosen project.
		return self.source.match("project") if self.source.has_project else "1 = 0"

	def _search_columns(self):
		columns = ["x.name LIKE @P@", "x.title LIKE @P@", "x.status LIKE @P@", "x.owner LIKE @P@",
			"EXISTS (SELECT 1 FROM `tabUser` u WHERE u.name = x.owner AND u.full_name LIKE @P@)"]
		if self.source.has_project:
			columns += ["x.project LIKE @P@", projects.search_clause("x.project")]
		columns += [f"x.{c.key} LIKE @P@" for c in self.source.extras if c.kind == "text"]
		return columns

	def _breakdown_by(self, key):
		by = next((b for b in self.source.breakdowns if b.key == key), None)
		if not by:
			frappe.throw(f"Unknown table: {key}")
		return by

	def _row_filter(self, status, by_key, by_value, proj):
		clauses, params = [self.scope_sql(), STATUS_SQL.get(status, STATUS_SQL["all"])], dict(self.params)
		if by_key:
			by = self._breakdown_by(by_key)
			params["by_value"] = by_value
			if by.column:
				clauses.append(f"COALESCE(CAST(x.{by.column} AS CHAR), '{sources.NOT_SET}') = %(by_value)s")
			else:
				clauses.append(by.match_sql)
		if proj:
			clauses.append("x.project IS NULL" if proj == sources.NO_PROJECT else self.source.match("proj"))
			params["proj"] = proj
		return " AND ".join(clauses), params

	def _breakdown(self, by):
		"""One row per value: documents, amount and quantity."""
		order = "label DESC" if by.kind == "date" else "docs DESC, amount DESC, label"
		if by.column:
			sql = f"""
				SELECT COALESCE(CAST(x.{by.column} AS CHAR), '{sources.NOT_SET}') AS label, COUNT(*) AS docs,
					SUM(x.amount) AS amount, SUM(x.qty) AS qty
				FROM ({self.source.base}) x
				WHERE {self.scope_sql()} AND {STATUS_SQL["all"]}
				GROUP BY label ORDER BY {order} LIMIT {MAX_GROUPS}
			"""
		else:
			owner = "AND r.owner IN %(users)s" if self.source.attributed else ""
			within = (
				f"AND r.name IN (SELECT x.name FROM ({self.source.base}) x WHERE {self._project_sql()})"
				if "project" in self.params else ""
			)
			sql = f"""
				SELECT r.value AS label, COUNT(DISTINCT r.name) AS docs, SUM(r.amount) AS amount, SUM(r.qty) AS qty
				FROM ({by.rows_sql}) r
				WHERE r.posting_date BETWEEN %(from_date)s AND %(to_date)s {owner} AND r.docstatus < 2 {within}
				GROUP BY label ORDER BY {order} LIMIT {MAX_GROUPS}
			"""
		return [self._clean(r) for r in frappe.db.sql(sql, self.params, as_dict=True)]

	def _by_project(self):
		# A project picked in the filter bar keeps only its own row.
		only = "AND p.project = %(project)s" if "project" in self.params else ""
		owner = "AND p.owner IN %(users)s" if self.source.attributed else ""
		rows = frappe.db.sql(
			f"""
			SELECT p.project AS label, COUNT(DISTINCT p.name) AS docs, SUM(p.amount) AS amount, SUM(p.qty) AS qty
			FROM ({self.source.project_rows}) p
			WHERE p.posting_date BETWEEN %(from_date)s AND %(to_date)s {owner}
				AND p.docstatus < 2 {only}
			GROUP BY p.project
			ORDER BY docs DESC, amount DESC, label
			LIMIT {MAX_GROUPS}
			""",
			self.params,
			as_dict=True,
		)
		return projects.label_rows([self._clean(r) for r in rows])

	def _tidy_rows(self, rows):
		if self.source.has_project:
			projects.show_rows(rows)
		names = full_names({r["owner"] for r in rows})
		kinds = {c.key: c.kind for c in self.source.list_columns()}
		for r in rows:
			r["owner_name"] = names[r["owner"]]
			r["posting_date"] = str(r["posting_date"])
			for key, kind in kinds.items():
				if kind in ("money", "qty"):
					r[key] = round(float(r.get(key) or 0), 2)
				elif kind == "date":
					r[key] = str(r[key]) if r.get(key) else None
			for key in ("creation", "modified"):
				r.pop(key, None)

	def _with_days(self, row):
		"""Add the average days to submit. None when nothing was submitted, and for a type that cannot be submitted."""
		row["avg_days"] = average_days(row.get("turn_seconds", 0), row.get("submitted", 0)) if self.source.submittable else None
		return row

	def _clean(self, row):
		"""SQL sums come back as Decimal or None. Make them plain numbers."""
		out = {}
		for key, value in row.items():
			if key == "label":
				out[key] = value
			elif key in NUMBER_KEYS:
				out[key] = round(float(value or 0), 2)
			else:
				out[key] = int(value or 0)
		if "turn_seconds" in out and not self.source.submittable:
			out["turn_seconds"] = 0
		return out


def average_days(seconds, submitted):
	return round(seconds / SECONDS_PER_DAY / submitted, 1) if submitted else None
