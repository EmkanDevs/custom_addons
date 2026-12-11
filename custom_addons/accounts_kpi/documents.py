"""Counts, amounts and record lists for one document type (see sources.py).

Rules, all fixed here so the numbers are explainable:
- A document belongs to the user who created it (owner).
- It counts in the period of its posting date.
- Cancelled documents are left out of every number. Needs Attention lists them.
SQL fragments are fixed strings. User input only travels as query parameters.
"""
import frappe

from custom_addons.accounts_kpi import sources
from custom_addons.accounts_kpi.scope import full_names, users_in_scope
from custom_addons.it_kpi import search as text_search

IN_PERIOD = "x.posting_date BETWEEN %(from_date)s AND %(to_date)s"
STATUS_SQL = {"all": "x.docstatus < 2", "submitted": "x.docstatus = 1", "draft": "x.docstatus = 0"}
# Time from creation to the last save of a submitted document. Frappe keeps no submit time, so this is the closest
# honest measure: a later edit of a submitted document moves it.
TURN_SQL = "SUM(CASE WHEN x.docstatus = 1 THEN GREATEST(TIMESTAMPDIFF(SECOND, x.creation, x.modified), 0) END)"
SECONDS_PER_DAY = 86400
STATUS_NAME = {0: "Draft", 1: "Submitted", 2: "Cancelled"}
MAX_GROUPS = 200

# What a typed word is looked for in. @P@ is where the word goes.
SEARCH_COLUMNS = [
	"x.name LIKE @P@", "x.dimension LIKE @P@", "x.project LIKE @P@", "x.owner LIKE @P@",
	"EXISTS (SELECT 1 FROM `tabUser` u WHERE u.name = x.owner AND u.full_name LIKE @P@)",
]


class Documents:
	def __init__(self, ctx, source):
		self.source = source
		self.picked = ctx["filters"].get("accountant")
		self.params = {
			"from_date": ctx["filters"].from_date,
			"to_date": ctx["filters"].to_date,
			"users": tuple(users_in_scope(ctx)) or ("",),
		}
		if ctx["filters"].get("project"):
			self.params["project"] = ctx["filters"].project

	def overview(self):
		"""Cards, and the By table and By Project table."""
		return {
			"cards": self.cards(),
			"by_dimension": self._by_dimension(),
			"by_project": self._by_project(),
			"by_label": self.source.by_label,
			"amount_label": self.source.amount_label,
		}

	def cards(self):
		row = frappe.db.sql(
			f"""
			SELECT COUNT(*) AS docs, SUM(x.docstatus = 1) AS submitted, SUM(x.docstatus = 0) AS drafts,
				SUM(x.amount) AS amount, {TURN_SQL} AS turn_seconds
			FROM ({self.source.base}) x
			WHERE {self.scope_sql()} AND {STATUS_SQL["all"]}
			""",
			self.params,
			as_dict=True,
		)[0]
		return self._with_days(self._clean(row))

	def per_user(self):
		"""Map user id to their documents, drafts and amount."""
		rows = frappe.db.sql(
			f"""
			SELECT x.owner AS user, COUNT(*) AS docs, SUM(x.docstatus = 0) AS drafts, SUM(x.amount) AS amount,
				SUM(x.docstatus = 1) AS submitted, {TURN_SQL} AS turn_seconds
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

	def rows(self, status="all", by=None, proj=None, limit=10, offset=0, search=None):
		"""One page of documents. `by` and `proj` narrow to a By value or a project. `search` narrows by typed words."""
		where, params = self._row_filter(status, by, proj)
		where += " AND " + text_search.clause(search, SEARCH_COLUMNS, params)
		total = frappe.db.sql(f"SELECT COUNT(*) FROM ({self.source.base}) x WHERE {where}", params)[0][0]
		rows = frappe.db.sql(
			f"""
			SELECT x.name, x.posting_date, x.dimension, x.project, x.amount, x.docstatus, x.owner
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
		"""Period, the users in scope and the project filter."""
		project = self.source.match("project") if "project" in self.params else "1 = 1"
		return f"({IN_PERIOD} AND x.owner IN %(users)s AND {project})"

	def _row_filter(self, status, by, proj):
		clauses, params = [self.scope_sql(), STATUS_SQL.get(status, STATUS_SQL["all"])], dict(self.params)
		if by:
			clauses.append("x.dimension = %(by)s")
			params["by"] = by
		if proj:
			clauses.append(self.source.no_project_match if proj == sources.NO_PROJECT else self.source.match("proj"))
			params["proj"] = proj
		return " AND ".join(clauses), params

	def _by_dimension(self):
		rows = frappe.db.sql(
			f"""
			SELECT x.dimension AS label, COUNT(*) AS docs, SUM(x.amount) AS amount
			FROM ({self.source.base}) x
			WHERE {self.scope_sql()} AND {STATUS_SQL["all"]}
			GROUP BY x.dimension
			ORDER BY amount DESC, docs DESC, label
			LIMIT {MAX_GROUPS}
			""",
			self.params,
			as_dict=True,
		)
		return [self._clean(r) for r in rows]

	def _by_project(self):
		# A project picked in the filter bar keeps only its own row.
		only = "AND p.project = %(project)s" if "project" in self.params else ""
		rows = frappe.db.sql(
			f"""
			SELECT p.project AS label, COUNT(DISTINCT p.name) AS docs, SUM(p.amount) AS amount
			FROM ({self.source.project_rows}) p
			WHERE p.posting_date BETWEEN %(from_date)s AND %(to_date)s AND p.owner IN %(users)s
				AND p.docstatus < 2 {only}
			GROUP BY p.project
			ORDER BY amount DESC, docs DESC, label
			LIMIT {MAX_GROUPS}
			""",
			self.params,
			as_dict=True,
		)
		return [self._clean(r) for r in rows]

	def _tidy_rows(self, rows):
		names = full_names({r["owner"] for r in rows})
		for r in rows:
			r["owner_name"] = names[r["owner"]]
			r["posting_date"] = str(r["posting_date"])
			r["amount"] = round(float(r["amount"] or 0), 2)
			r["status"] = STATUS_NAME[r["docstatus"]]

	@staticmethod
	def _with_days(row):
		"""Add the average days to submit. None when nothing was submitted."""
		row["avg_days"] = average_days(row.get("turn_seconds", 0), row.get("submitted", 0))
		return row

	@staticmethod
	def _clean(row):
		"""SQL sums come back as Decimal or None. Make them plain numbers."""
		out = {}
		for key, value in row.items():
			if key == "label":
				out[key] = value
			elif key == "amount":
				out[key] = round(float(value or 0), 2)
			else:
				out[key] = int(value or 0)
		return out


def average_days(seconds, submitted):
	return round(seconds / SECONDS_PER_DAY / submitted, 1) if submitted else None
