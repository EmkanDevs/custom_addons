"""Things that need attention, as counts and as lists of records.

Pending (a snapshot of now, the period does not apply):
- Requests Without PO: purchase requests in Pending Procurement with no Purchase Order for over PENDING_DAYS days.
  Other departments raise them, so they show for the whole team, not for one buyer.
- Late Purchase Orders: submitted orders past their required date and not fully received.
- Unacknowledged PO Invoices: an acknowledgement still not acknowledged after PENDING_DAYS days.
- Draft documents of the buyer that have waited more than PENDING_DAYS days.
Accuracy (documents of the period):
- Cancelled documents, documents with no project, and suppliers that lack an address, attachment, bank or tax ID.
All follow the user and project filters. A project filter keeps only documents of that project,
so "no project" is empty then.
SQL fragments are fixed strings. User input only travels as query parameters.
"""
import frappe
from frappe import _

from custom_addons.it_kpi import search as text_search
from custom_addons.purchasing_kpi import sources
from custom_addons.purchasing_kpi.documents import IN_PERIOD
from custom_addons.purchasing_kpi.scope import full_names, users_in_scope

PENDING_DAYS = 3
MAX_PAGE_SIZE = 100
GROUPS = ("pending", "accuracy")
# Names that stand for several kinds: the buyer's own old drafts.
PSEUDO_GROUPS = {"drafts": [f"draft_{s.key}" for s in sources.SOURCES if s.submittable and s.attributed]}
# Used by the To-Do panel to show fewer cards: everything that waits, and everything that needs fixing.
PSEUDO_GROUPS["waiting"] = PSEUDO_GROUPS["drafts"] + ["unacknowledged", "late_po"]
PSEUDO_GROUPS["fixes"] = ["cancelled", "no_project", "supplier_incomplete"]
OLD_DRAFT = "x.docstatus = 0 AND x.creation < DATE_SUB(NOW(), INTERVAL %(days)s DAY)"
OLD_DATE = "x.posting_date < DATE_SUB(CURDATE(), INTERVAL %(days)s DAY)"

# kind, group, title, sub title, colour
KINDS = [
	("mr_no_po", "pending", "Requests Without PO", f"Pending Procurement, no PO for over {PENDING_DAYS} days", "red"),
	("late_po", "pending", "Late Purchase Orders", "Past the required date and not fully received", "red"),
	("unacknowledged", "pending", "Unacknowledged PO Invoices", f"Not acknowledged for over {PENDING_DAYS} days", "amber"),
	*[(f"draft_{s.key}", "pending", f"Draft {s.title}", f"Draft for over {PENDING_DAYS} days", "amber")
		for s in sources.SOURCES if s.submittable and s.attributed],
	("cancelled", "accuracy", "Cancelled Documents", "Posted in the period, then cancelled", "red"),
	("no_project", "accuracy", "Without Project", "Posted in the period, no project", "purple"),
	("supplier_incomplete", "accuracy", "Incomplete Suppliers", "Created in the period, lacking address, bank, tax ID or attachment", "purple"),
]
ALL_KINDS = {k[0]: k for k in KINDS}  # every kind, even one no enabled type can produce yet
BY_KIND = dict(ALL_KINDS)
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
		if kind in PSEUDO_GROUPS:
			return PSEUDO_GROUPS[kind]
		if kind in GROUPS:
			return [k[0] for k in KINDS if k[1] == kind]
		if kind in ALL_KINDS:
			return [kind]
		frappe.throw(_("Unknown kind."))

	def _union(self, kinds):
		parts = [part for kind in kinds for part in self._parts(kind)]
		# No enabled type has this kind yet: an empty list with the same columns.
		empty = "SELECT '' AS kind, '' AS doctype, '' AS name, '' AS title, '' AS who, CURDATE() AS since FROM DUAL WHERE 1 = 0"
		return " UNION ALL ".join(parts) or empty

	def _parts(self, kind):
		"""One SELECT per document type that the kind applies to."""
		return [self._select(kind, s) for s in sources.SOURCES if _rule(kind, s)]

	def _select(self, kind, source):
		where, since, title = _rule(kind, source)
		project = source.match("project") if self.project and source.has_project else ("1 = 0" if self.project else "1 = 1")
		# "No project" cannot hold under a project filter, whatever the type.
		if kind == "no_project" and self.project:
			where = "1 = 0"
		owner = "x.owner IN %(users)s AND " if source.attributed else ""
		return f"""
			SELECT '{kind}' AS kind, '{source.doctype}' AS doctype, x.name, {title} AS title, x.owner AS who,
				{since} AS since
			FROM ({source.base}) x
			WHERE {where} AND {owner}{project}
		"""

	def _tidy(self, rows):
		names = full_names({r["who"] for r in rows})
		for r in rows:
			r["who"] = names[r["who"]]
			r["label"] = ALL_KINDS[r["kind"]][2]
			r["since"] = str(r["since"])[:10] if r["since"] else None
			r["age_days"] = int(r["age_days"] or 0)


def _rule(kind, source):
	"""(where, since column, title column) when the kind applies to the type, else None."""
	if kind == "mr_no_po":
		return (f"x.docstatus = 1 AND x.has_po = 'No' AND {OLD_DATE}", "x.posting_date", "x.title") if source.key == "material_request" else None
	if kind == "late_po":
		# Open orders only: a closed, completed or fully received order is not late, however old its date.
		late = ("x.docstatus = 1 AND x.required_by < CURDATE() AND x.per_received < 100 "
			"AND x.status NOT IN ('Closed', 'Completed', 'Cancelled', 'On Hold', 'Delivered')")
		return (late, "x.required_by", "x.title") if source.key == "purchase_order" else None
	if kind == "unacknowledged":
		return (f"x.acknowledged = 'No' AND {OLD_DATE}", "x.posting_date", "x.title") if source.key == "po_invoice_ack" else None
	if kind == "supplier_incomplete":
		return (f"x.missing != '' AND {IN_PERIOD}", "x.posting_date", "x.missing") if source.key == "supplier" else None
	if kind.startswith("draft_"):
		return (OLD_DRAFT, "x.creation", "x.title") if kind == f"draft_{source.key}" and source.submittable and source.attributed else None
	if kind == "cancelled":
		return (f"x.docstatus = 2 AND {IN_PERIOD}", "x.posting_date", "x.title") if source.submittable and source.attributed else None
	if kind == "no_project":
		return (f"x.docstatus < 2 AND x.project IS NULL AND {IN_PERIOD}", "x.posting_date", "x.title") if source.has_project and source.attributed else None
	return None


# Hide the kinds that no enabled type can produce yet.
KINDS = [k for k in KINDS if any(_rule(k[0], s) for s in sources.SOURCES)]
BY_KIND = {k[0]: k for k in KINDS}
