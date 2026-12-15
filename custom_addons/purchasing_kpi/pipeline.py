"""The request-to-order pipeline: where each purchase request is, and how long each step takes.

Each Material Request of the period (the same ones the Material Request source counts) moves through:
Requested, RFQ sent, Quotation received, Ordered. A request is at the furthest step it has reached, found
through the Material Request link on the RFQ, Supplier Quotation and Purchase Order lines.

Requests come from other departments, so they are never tied to a buyer. When one buyer is picked, only the
RFQs, quotations and orders that buyer created count as steps.
"""
import frappe

from custom_addons.it_kpi import search as text_search
from custom_addons.purchasing_kpi import projects, sources
from custom_addons.purchasing_kpi.scope import users_in_scope

# key, label, what a request there is waiting for
STAGES = [
	("requested", "Requested", "Waiting for an RFQ"),
	("rfq", "RFQ Sent", "Waiting for a quotation"),
	("quotation", "Quotation Received", "Waiting for a purchase order"),
	("ordered", "Ordered", "Purchase order raised"),
]
STAGE_KEYS = [s[0] for s in STAGES]
OPEN_STAGES = STAGE_KEYS[:-1]
MAX_PAGE_SIZE = 100
# What each list filter keeps. A step card counts the requests that reached the step, so its list does too.
REACHED = {
	"all": "1 = 1",
	"open": "u.stage != 'ordered'",
	"requested": "1 = 1",
	"rfq": "u.rfq_date IS NOT NULL",
	"quotation": "u.sq_date IS NOT NULL",
	"ordered": "u.po_date IS NOT NULL",
}
SEARCH_COLUMNS = ["u.name LIKE @P@", "u.title LIKE @P@", "u.project LIKE @P@", projects.search_clause("u.project")]

# One date per step: the first live document of that kind that names the request on a line. Grouped once per
# step and joined, because a lookup per request scans every RFQ line (RFQ Item.material_request has no index).
_STEP = """LEFT JOIN (SELECT i.material_request, MIN(d.transaction_date) AS step_date
	FROM `tab{item}` i INNER JOIN `tab{doctype}` d ON d.name = i.parent
	WHERE d.docstatus < 2 AND IFNULL(i.material_request, '') != '' {owner}
	GROUP BY i.material_request) {alias} ON {alias}.material_request = x.name"""
_STEPS = {
	"rfq_date": ("Request for Quotation", "Request for Quotation Item"),
	"sq_date": ("Supplier Quotation", "Supplier Quotation Item"),
	"po_date": ("Purchase Order", "Purchase Order Item"),
}


class Pipeline:
	def __init__(self, ctx):
		filters = ctx["filters"]
		self.params = {"from_date": filters.from_date, "to_date": filters.to_date}
		self.project = filters.get("project")
		if self.project:
			self.params["project"] = self.project
		# Everyone's steps count, unless one buyer is picked.
		self.buyer_only = bool(filters.get("buyer")) or ctx["staff_only"]
		if self.buyer_only:
			self.params["users"] = tuple(users_in_scope(ctx)) or ("",)

	def data(self):
		row = frappe.db.sql(
			f"""
			SELECT COUNT(*) AS total, SUM(p.rfq_date IS NOT NULL) AS rfq, SUM(p.sq_date IS NOT NULL) AS quotation,
				SUM(p.po_date IS NOT NULL) AS ordered,
				AVG(GREATEST(DATEDIFF(p.rfq_date, p.posting_date), 0)) AS days_to_rfq,
				AVG(GREATEST(DATEDIFF(p.sq_date, p.rfq_date), 0)) AS days_to_quotation,
				AVG(GREATEST(DATEDIFF(p.po_date, p.sq_date), 0)) AS days_to_order,
				AVG(GREATEST(DATEDIFF(p.po_date, p.posting_date), 0)) AS days_total,
				{", ".join(f"SUM(p.stage = '{key}') AS at_{key}" for key in STAGE_KEYS)}
			FROM ({self._base()}) p
			""",
			self.params,
			as_dict=True,
		)[0]
		reached = [int(row.total or 0), int(row.rfq or 0), int(row.quotation or 0), int(row.ordered or 0)]
		# Each count is the requests that got to the step, so the open ones are the gaps between steps.
		return {
			"total": reached[0],
			"stages": [
				{"key": key, "label": label, "sub": sub, "reached": reached[i], "at": int(row[f"at_{key}"] or 0)}
				for i, (key, label, sub) in enumerate(STAGES)
			],
			"days": {k: _round(row[k]) for k in ("days_to_rfq", "days_to_quotation", "days_to_order", "days_total")},
		}

	def rows(self, stage="open", limit=10, offset=0, search=None):
		"""One page of requests. stage is a step (the requests that reached it), "open" (not ordered yet) or "all"."""
		params = dict(self.params)
		where = text_search.clause(search, SEARCH_COLUMNS, params)
		stage_sql = REACHED.get(stage)
		if stage_sql is None:
			frappe.throw(frappe._("Unknown stage."))
		base = f"""
			SELECT p.*, COALESCE(p.po_date, p.sq_date, p.rfq_date, p.posting_date) AS since FROM ({self._base()}) p
		"""
		total = frappe.db.sql(f"SELECT COUNT(*) FROM ({base}) u WHERE {stage_sql} AND {where}", params)[0][0]
		# Open requests: the longest wait first. Ordered ones: the latest first.
		order = "u.since DESC" if stage == "ordered" else "u.since ASC"
		params.update(limit=limit, offset=offset)
		rows = frappe.db.sql(
			f"""
			SELECT u.name, u.title, u.project, u.posting_date, u.stage, u.since, u.rfq_date, u.sq_date, u.po_date,
				DATEDIFF(CURDATE(), u.since) AS age_days, u.qty
			FROM ({base}) u WHERE {stage_sql} AND {where}
			ORDER BY {order}, u.name LIMIT %(limit)s OFFSET %(offset)s
			""",
			params,
			as_dict=True,
		)
		projects.show_rows(rows)
		return {"total": total, "rows": rows}

	def _base(self):
		"""One row per request of the period with the date of each step and the step it is at."""
		source = sources.BY_KEY["material_request"]
		owner = "AND d.owner IN %(users)s" if self.buyer_only else ""
		columns = ", ".join(f"{column}.step_date AS {column}" for column in _STEPS)
		joins = "\n".join(
			_STEP.format(doctype=doctype, item=item, owner=owner, alias=column) for column, (doctype, item) in _STEPS.items()
		)
		project = f"AND {source.match('project')}" if self.project else ""
		return f"""
			SELECT s.*, CASE WHEN s.po_date IS NOT NULL THEN 'ordered' WHEN s.sq_date IS NOT NULL THEN 'quotation'
				WHEN s.rfq_date IS NOT NULL THEN 'rfq' ELSE 'requested' END AS stage
			FROM (
				SELECT x.name, x.title, x.project, x.posting_date, x.qty, {columns}
				FROM ({source.base}) x
				{joins}
				WHERE x.posting_date BETWEEN %(from_date)s AND %(to_date)s AND x.docstatus < 2 {project}
			) s
		"""


def _round(value):
	return None if value is None else round(float(value), 1)
