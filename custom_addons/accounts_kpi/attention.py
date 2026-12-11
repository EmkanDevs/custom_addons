"""Things that need attention, as counts and as lists of records.

- pending: draft documents that have waited more than PENDING_DAYS days. A snapshot of now.
- accuracy: cancelled documents posted in the period, and documents posted in the period with no project.
Both follow the user and project filters. A project filter keeps only documents of that project,
so "no project" is empty then.
SQL fragments are fixed strings. User input only travels as query parameters.
"""
import frappe
from frappe import _

from custom_addons.accounts_kpi import sources
from custom_addons.accounts_kpi.documents import IN_PERIOD
from custom_addons.accounts_kpi.scope import full_names, users_in_scope
from custom_addons.it_kpi import search as text_search

PENDING_DAYS = 3
MAX_PAGE_SIZE = 100
GROUPS = ("pending", "accuracy")

# kind, group, title, sub title, colour
KINDS = [
	*[(f"draft_{s.key}", "pending", f"Draft {s.title}", f"Draft for over {PENDING_DAYS} days", "amber")
		for s in sources.SOURCES],
	("cancelled", "accuracy", "Cancelled Documents", "Posted in the period, then cancelled", "red"),
	("no_project", "accuracy", "Without Project", "Posted in the period, no project", "purple"),
]
BY_KIND = {k[0]: k for k in KINDS}
# What a typed word is looked for in. @P@ is where the word goes.
SEARCH_COLUMNS = [
	"u.name LIKE @P@", "u.title LIKE @P@", "u.doctype LIKE @P@", "u.who LIKE @P@",
	"EXISTS (SELECT 1 FROM `tabUser` uu WHERE uu.name = u.who AND uu.full_name LIKE @P@)",
]


class Attention:
	def __init__(self, ctx):
		self.params = {
			"from_date": ctx["filters"].from_date,
			"to_date": ctx["filters"].to_date,
			"users": tuple(users_in_scope(ctx)) or ("",),
			"days": PENDING_DAYS,
		}
		self.project = ctx["filters"].get("project")
		if self.project:
			self.params["project"] = self.project

	def data(self):
		"""Counts for both groups."""
		return {group: self._tiles(group) for group in GROUPS}

	def rows(self, kind, limit=10, offset=0, search=None):
		"""One page of records. kind is one kind, or a whole group."""
		union = self._union(self._kinds_for(kind))
		params = dict(self.params)
		where = text_search.clause(search, SEARCH_COLUMNS, params)
		total = frappe.db.sql(f"SELECT COUNT(*) FROM ({union}) u WHERE {where}", params)[0][0]
		rows = frappe.db.sql(
			f"""
			SELECT u.kind, u.doctype, u.name, u.title, u.who, u.since, DATEDIFF(CURDATE(), u.since) AS age_days
			FROM ({union}) u
			WHERE {where}
			ORDER BY u.since, u.name
			LIMIT %(offset)s, %(limit)s
			""",
			{**params, "limit": min(max(int(limit), 1), MAX_PAGE_SIZE), "offset": max(int(offset), 0)},
			as_dict=True,
		)
		self._tidy(rows)
		return {"total": total, "rows": rows}

	def all_rows(self, limit):
		"""Every kind in one list. Used by the Excel export."""
		rows = frappe.db.sql(
			f"""
			SELECT u.kind, u.doctype, u.name, u.title, u.who, u.since, DATEDIFF(CURDATE(), u.since) AS age_days
			FROM ({self._union(list(BY_KIND))}) u ORDER BY u.kind, u.since, u.name LIMIT %(limit)s
			""",
			{**self.params, "limit": limit},
			as_dict=True,
		)
		self._tidy(rows)
		return rows

	def per_user(self):
		"""Map user id to their cancelled documents and documents without a project, as the tiles count them."""
		rows = frappe.db.sql(
			f"""
			SELECT u.who AS user, u.kind, COUNT(*) AS n
			FROM ({self._union(["cancelled", "no_project"])}) u
			GROUP BY u.who, u.kind
			""",
			self.params,
			as_dict=True,
		)
		out = {}
		for r in rows:
			out.setdefault(r["user"], {"cancelled": 0, "no_project": 0})[r["kind"]] = int(r["n"])
		return out

	def _tiles(self, group):
		return [
			{"kind": kind, "title": title, "sub": sub, "colour": colour, "count": self._count(kind)}
			for kind, g, title, sub, colour in KINDS
			if g == group
		]

	def _count(self, kind):
		return frappe.db.sql(f"SELECT COUNT(*) FROM ({self._union([kind])}) u", self.params)[0][0]

	def _kinds_for(self, kind):
		if kind in GROUPS:
			return [k[0] for k in KINDS if k[1] == kind]
		if kind in BY_KIND:
			return [kind]
		frappe.throw(_("Unknown kind."))

	def _union(self, kinds):
		parts = [part for kind in kinds for part in self._parts(kind)]
		return " UNION ALL ".join(parts)

	def _parts(self, kind):
		"""One SELECT per document type for the kind."""
		return [self._select(kind, s) for s in sources.SOURCES if kind in (f"draft_{s.key}", "cancelled", "no_project")]

	def _select(self, kind, source):
		where = {
			"cancelled": f"x.docstatus = 2 AND {IN_PERIOD}",
			"no_project": f"x.docstatus < 2 AND x.project IS NULL AND {IN_PERIOD}",
		}.get(kind, "x.docstatus = 0 AND x.creation < DATE_SUB(NOW(), INTERVAL %(days)s DAY)")
		project = source.match("project") if self.project else "1 = 1"
		since = "x.creation" if kind.startswith("draft_") else "x.posting_date"
		if kind == "no_project" and self.project:
			where = "1 = 0"
		return f"""
			SELECT '{kind}' AS kind, '{source.doctype}' AS doctype, x.name, x.dimension AS title, x.owner AS who,
				{since} AS since
			FROM ({source.base}) x
			WHERE {where} AND x.owner IN %(users)s AND {project}
		"""

	def _tidy(self, rows):
		names = full_names({r["who"] for r in rows})
		for r in rows:
			r["who"] = names[r["who"]]
			r["label"] = BY_KIND[r["kind"]][2]
			r["since"] = str(r["since"])[:10] if r["since"] else None
			r["age_days"] = int(r["age_days"] or 0)
