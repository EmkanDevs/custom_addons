"""The nine document types the Purchasing team works on, each as one SQL that returns the same base columns.

Base columns: name, owner, creation, modified, posting_date, docstatus, title, project, amount, qty, status,
plus the extra columns a type lists (for example has_rfq, required_by).
- posting_date is the date the type is counted by. Types without a posting date use their creation date.
- title is the party or subject of the document (supplier, requester ...). The page names it with `title_label`.
- project is a header project, or the projects of the lines joined with commas. NULL means none.
- amount is in company currency (Payment Request: its own currency). qty is the quantity the type is judged by.
- A type that is not submittable reports docstatus 1, so it counts as final and never as a draft.
- Yes/No columns hold the text "Yes" or "No", so they group and filter like any other text.

`project_match` tells if a document touches a project. `project_rows` gives one row per document and project,
with the share of the amount and the quantity that belongs to that project, for the By Project table.
A `Breakdown` is one "By" table. It groups on a column of the base query, or on its own SQL when the value lives in a
child table (suppliers of an RFQ).
SQL here is fixed text. User input only travels as query parameters. No percent sign may appear in the SQL,
because the queries run with parameters.
"""
from dataclasses import dataclass

import frappe

NO_PROJECT = "No project"
NOT_SET = "Not set"
STATUS_BY_DOCSTATUS = "CASE t.docstatus WHEN 1 THEN 'Submitted' WHEN 2 THEN 'Cancelled' ELSE 'Draft' END"


@dataclass(frozen=True)
class Column:
	"""One column of the record list. kind: text, date, yesno, money, qty, status, project, people."""

	key: str
	label: str
	kind: str = "text"


@dataclass(frozen=True)
class Breakdown:
	"""One By table. `column` is a column of the base query. `rows_sql` and `match_sql` replace it when the value
	comes from a child table: rows_sql returns name, owner, posting_date, docstatus, value, amount, qty and
	match_sql keeps the documents that have the value in %(by_value)s."""

	key: str
	label: str
	kind: str = "text"  # text, date or yesno. Date labels are shown as dates and sort newest first.
	column: str | None = None
	rows_sql: str | None = None
	match_sql: str | None = None


@dataclass(frozen=True)
class Source:
	key: str
	doctype: str
	title: str  # plural, for cards and tabs
	title_label: str  # what the title column is called (Supplier, Requested By ...)
	colour: str
	base: str
	amount_label: str | None = None  # None: the type has no amount
	qty_label: str | None = None  # None: the type has no quantity
	submittable: bool = True
	attributed: bool = True  # False: the documents are not made by the team, so they are not tied to a person
	has_project: bool = True
	extras: tuple = ()  # Column objects after the project column
	breakdowns: tuple = ()
	project_match: str = "1 = 0"  # SQL with x = a row of base and `{param}` for the parameter name
	project_rows: str = ""
	note: str = ""  # shown on the card, when the type needs explaining

	def match(self, param):
		return self.project_match.replace("{param}", param)

	def list_columns(self):
		"""The columns of the record list, in order. The page and the Excel export both use this."""
		cols = [Column("title", self.title_label)]
		if self.has_project:
			cols.append(Column("project", "Project", "project"))
		cols += list(self.extras)
		if self.qty_label:
			cols.append(Column("qty", self.qty_label, "qty"))
		if self.amount_label:
			cols.append(Column("amount", self.amount_label, "money"))
		cols.append(Column("status", "Status", "status"))
		cols.append(Column("owner_name", "Created By", "people"))
		return cols

	def as_context(self):
		return {
			"key": self.key, "doctype": self.doctype, "title": self.title, "title_label": self.title_label,
			"colour": self.colour, "amount_label": self.amount_label, "qty_label": self.qty_label,
			"submittable": self.submittable, "attributed": self.attributed, "has_project": self.has_project,
			"note": self.note,
			"columns": [{"key": c.key, "label": c.label, "kind": c.kind} for c in self.list_columns()],
			"breakdowns": [{"key": b.key, "label": b.label, "kind": b.kind} for b in self.breakdowns],
		}


# ---- project helpers

def _line_projects(table, column="project"):
	"""The distinct projects of a document's lines, as one text."""
	return f"""(SELECT GROUP_CONCAT(DISTINCT c.{column} ORDER BY c.{column} SEPARATOR ', ') FROM `tab{table}` c
		WHERE c.parent = t.name AND IFNULL(c.{column}, '') != '')"""


def _project_expr(header=None, table=None, column="project"):
	parts = []
	if header:
		parts.append(f"NULLIF(t.{header}, '')")
	if table:
		parts.append(_line_projects(table, column))
	return parts[0] if len(parts) == 1 else f"COALESCE({', '.join(parts)})"


def _project_match(doctype, header=None, table=None, column="project"):
	tests = []
	if header:
		tests.append(f"EXISTS (SELECT 1 FROM `tab{doctype}` h WHERE h.name = x.name AND h.{header} = %({{param}})s)")
	if table:
		tests.append(f"EXISTS (SELECT 1 FROM `tab{table}` c WHERE c.parent = x.name AND c.{column} = %({{param}})s)")
	return "(" + " OR ".join(tests) + ")"


def _project_rows(base, doctype, header=None, table=None, column="project", weight=None, qty="c.qty"):
	"""One row per document and project. A line without a project falls back to the header project.

	The amount of a document is shared between its projects by line weight, so the By Project amounts add up to the
	document amounts. `weight` is the SQL of a line's share (None: the whole amount goes to the first row)."""
	header_pick = f"NULLIF(h.{header}, '')" if header else "NULL"
	header_join = f"LEFT JOIN `tab{doctype}` h ON h.name = x.name" if header else ""
	if not table:
		return f"""
			SELECT x.name, x.owner, x.posting_date, x.docstatus, COALESCE({header_pick}, '{NO_PROJECT}') AS project,
				x.amount, x.qty
			FROM ({base}) x {header_join}
		"""
	line_project = f"NULLIF(c.{column}, '')"
	share = (
		f"COALESCE(x.amount * SUM({weight}) / NULLIF((SELECT SUM({weight.replace('c.', 'c2.')}) FROM `tab{table}` c2 "
		f"WHERE c2.parent = x.name), 0), x.amount)"
		if weight else "x.amount"
	)
	return f"""
		SELECT x.name, x.owner, x.posting_date, x.docstatus,
			COALESCE({line_project}, {header_pick}, '{NO_PROJECT}') AS project,
			{share} AS amount, COALESCE(SUM({qty}), x.qty) AS qty
		FROM ({base}) x LEFT JOIN `tab{table}` c ON c.parent = x.name {header_join}
		GROUP BY x.name, x.owner, x.posting_date, x.docstatus, x.amount, x.qty, project
	"""


# ---- the nine base queries

YES = "'Yes'"
NO = "'No'"

_SUPPLIER_FLAGS = f"""
	SELECT t.name, t.owner, t.creation, t.modified, DATE(t.creation) AS posting_date, 1 AS docstatus,
		COALESCE(NULLIF(t.supplier_name, ''), t.name) AS title, NULL AS project, 0 AS amount, 0 AS qty,
		IF(t.disabled = 1, 'Disabled', 'Enabled') AS status,
		IF(IFNULL(t.supplier_primary_address, '') != '' OR EXISTS (SELECT 1 FROM `tabDynamic Link` dl
			WHERE dl.parenttype = 'Address' AND dl.link_doctype = 'Supplier' AND dl.link_name = t.name), {YES}, {NO}) AS has_address,
		IF(EXISTS (SELECT 1 FROM `tabFile` f WHERE f.attached_to_doctype = 'Supplier' AND f.attached_to_name = t.name),
			{YES}, {NO}) AS has_attachments,
		IF(IFNULL(t.default_bank_account, '') != '' OR IFNULL(t.custom_default_bank_account, '') != ''
			OR IFNULL(t.custom_default_iban_no, '') != '' OR EXISTS (SELECT 1 FROM `tabBank Account` b
			WHERE b.party_type = 'Supplier' AND b.party = t.name), {YES}, {NO}) AS has_bank,
		IF(IFNULL(t.tax_id, '') != '', {YES}, {NO}) AS has_tax_id
	FROM `tabSupplier` t
"""
# `missing` says what is lacking, for the Needs Attention list.
SUPPLIER = f"""
	SELECT s.*, CONCAT_WS(', ', IF(s.has_address = 'No', 'Address', NULL), IF(s.has_attachments = 'No', 'Attachments', NULL),
		IF(s.has_bank = 'No', 'Bank', NULL), IF(s.has_tax_id = 'No', 'Tax ID', NULL)) AS missing
	FROM ({_SUPPLIER_FLAGS}) s
"""

_RFQ_OF_MR = """EXISTS (SELECT 1 FROM `tabRequest for Quotation Item` i INNER JOIN `tabRequest for Quotation` r
	ON r.name = i.parent AND r.docstatus < 2 WHERE i.material_request = t.name)"""
_PO_OF_MR = """EXISTS (SELECT 1 FROM `tabPurchase Order Item` i INNER JOIN `tabPurchase Order` p
	ON p.name = i.parent AND p.docstatus < 2 WHERE i.material_request = t.name)"""
# Only purchase requests that reached the procurement step. A service request and a fixed asset request are handled
# elsewhere. custom_fixed_asset holds large stray numbers on old rows, so only the real value 1 counts as set.
MATERIAL_REQUEST = f"""
	SELECT t.name, t.owner, t.creation, t.modified, t.transaction_date AS posting_date, t.docstatus,
		COALESCE(NULLIF(t.custom_employee_name, ''), (SELECT u.full_name FROM `tabUser` u WHERE u.name = t.owner), t.owner) AS title,
		{_project_expr("custom_project", "Material Request Item")} AS project, 0 AS amount,
		(SELECT SUM(i.qty) FROM `tabMaterial Request Item` i WHERE i.parent = t.name) AS qty,
		COALESCE(NULLIF(t.status, ''), 'Pending') AS status, t.schedule_date AS required_by,
		IF({_RFQ_OF_MR}, {YES}, {NO}) AS has_rfq, IF({_PO_OF_MR}, {YES}, {NO}) AS has_po
	FROM `tabMaterial Request` t
	WHERE t.material_request_type = 'Purchase' AND t.workflow_state = 'Pending Procurement'
		-- CPC also skips its "Service Request" (nonstock_purchase) requests. This site has no such field:
		-- its custom_nonstock_purchase means a non-stock item, which procurement still buys.
		AND IFNULL(t.custom_fixed_asset, 0) != 1
"""

PURCHASE_ORDER = f"""
	SELECT t.name, t.owner, t.creation, t.modified, t.transaction_date AS posting_date, t.docstatus,
		COALESCE(NULLIF(t.supplier_name, ''), NULLIF(t.supplier, ''), '{NOT_SET}') AS title,
		{_project_expr("project", "Purchase Order Item")} AS project, t.base_grand_total AS amount, t.total_qty AS qty,
		COALESCE(NULLIF(t.status, ''), {STATUS_BY_DOCSTATUS}) AS status, t.schedule_date AS required_by,
		IFNULL(t.per_received, 0) AS per_received
	FROM `tabPurchase Order` t
"""

_RFQ_SUPPLIER = "COALESCE(NULLIF(s.supplier_name, ''), NULLIF(s.supplier, ''))"
REQUEST_FOR_QUOTATION = f"""
	SELECT t.name, t.owner, t.creation, t.modified, t.transaction_date AS posting_date, t.docstatus,
		COALESCE((SELECT GROUP_CONCAT({_RFQ_SUPPLIER} ORDER BY s.idx SEPARATOR ', ')
			FROM `tabRequest for Quotation Supplier` s WHERE s.parent = t.name), '{NOT_SET}') AS title,
		{_project_expr(None, "Request for Quotation Item", "project_name")} AS project, 0 AS amount,
		(SELECT SUM(i.qty) FROM `tabRequest for Quotation Item` i WHERE i.parent = t.name) AS qty,
		COALESCE(NULLIF(t.status, ''), {STATUS_BY_DOCSTATUS}) AS status
	FROM `tabRequest for Quotation` t
"""

SUPPLIER_QUOTATION = f"""
	SELECT t.name, t.owner, t.creation, t.modified, t.transaction_date AS posting_date, t.docstatus,
		COALESCE(NULLIF(t.supplier_name, ''), NULLIF(t.supplier, ''), '{NOT_SET}') AS title,
		{_project_expr("project", "Supplier Quotation Item")} AS project, t.base_grand_total AS amount, t.total_qty AS qty,
		COALESCE(NULLIF(t.status, ''), {STATUS_BY_DOCSTATUS}) AS status
	FROM `tabSupplier Quotation` t
"""

_BID_SUPPLIER = "COALESCE(NULLIF(d.supplier_name, ''), NULLIF(d.supplier, ''))"
BID_TABULATION = f"""
	SELECT t.name, t.owner, t.creation, t.modified, DATE(t.creation) AS posting_date, t.docstatus,
		COALESCE((SELECT GROUP_CONCAT(DISTINCT {_BID_SUPPLIER} SEPARATOR ', ') FROM `tabDiscussion` d WHERE d.parent = t.name),
			NULLIF(t.supplier, ''), '{NOT_SET}') AS title,
		NULL AS project, 0 AS amount, 0 AS qty, {STATUS_BY_DOCSTATUS} AS status,
		COALESCE((SELECT s.supplier_name FROM `tabSupplier` s WHERE s.name = t.final_supplier), NULLIF(t.final_supplier, ''),
			'Not selected') AS final_supplier
	FROM `tabBid Tabulation Discussion` t
"""

# Purchasing blanket orders only. The doctype is shared with Selling.
BLANKET_ORDER = f"""
	SELECT t.name, t.owner, t.creation, t.modified, COALESCE(t.order_date, t.from_date, DATE(t.creation)) AS posting_date,
		t.docstatus, COALESCE(NULLIF(t.supplier_name, ''), NULLIF(t.supplier, ''), '{NOT_SET}') AS title,
		{_project_expr("project", "Blanket Order Item")} AS project,
		COALESCE((SELECT SUM(i.qty * i.rate) FROM `tabBlanket Order Item` i WHERE i.parent = t.name), 0) AS amount,
		COALESCE((SELECT SUM(i.qty) FROM `tabBlanket Order Item` i WHERE i.parent = t.name), 0) AS qty,
		COALESCE(NULLIF(t.workflow_state, ''), {STATUS_BY_DOCSTATUS}) AS status,
		IF(t.cpc_is_subcontracting = 1, {YES}, {NO}) AS subcontracting,
		IF(t.blanket_order_po_exemption = 1, {YES}, {NO}) AS po_exemption
	FROM `tabBlanket Order` t
	WHERE t.blanket_order_type = 'Purchasing'
"""

# Not submittable. qty is the number of purchase orders on the acknowledgement, amount their total.
PO_INVOICE_ACK = f"""
	SELECT t.name, t.owner, t.creation, t.modified, DATE(t.creation) AS posting_date,
		1 AS docstatus,
		COALESCE((SELECT GROUP_CONCAT(DISTINCT NULLIF(r.supplier_name, '') SEPARATOR ', ')
			FROM `tabPurchase Order Reference` r WHERE r.parent = t.name), '{NOT_SET}') AS title,
		NULL AS project,
		COALESCE((SELECT SUM(r.total_amount) FROM `tabPurchase Order Reference` r WHERE r.parent = t.name), 0) AS amount,
		(SELECT COUNT(*) FROM `tabPurchase Order Reference` r WHERE r.parent = t.name) AS qty,
		IF(t.acknowledgement = 1, 'Acknowledged', 'Pending') AS status,
		IF(t.acknowledgement = 1, {YES}, {NO}) AS acknowledged
	FROM `tabPO Invoice Acknowledgement` t
"""

PAYMENT_REQUEST = f"""
	SELECT t.name, t.owner, t.creation, t.modified, COALESCE(t.transaction_date, DATE(t.creation)) AS posting_date, t.docstatus,
		COALESCE(NULLIF(t.party_name, ''), NULLIF(t.party, ''), '{NOT_SET}') AS title,
		NULLIF(t.project, '') AS project, t.grand_total AS amount, 0 AS qty,
		COALESCE(NULLIF(t.status, ''), {STATUS_BY_DOCSTATUS}) AS status,
		IF(t.docstatus = 1 AND IFNULL(t.outstanding_amount, 0) <= 0, {YES}, {NO}) AS paid,
		IF(t.docstatus = 1, IFNULL(t.outstanding_amount, 0), 0) AS outstanding
	FROM `tabPayment Request` t
"""


# ---- breakdowns

def _date_breakdown():
	return Breakdown("date", "Date", "date", column="posting_date")


def _child_supplier_breakdown(base, child, value_sql, label="Supplier", key="supplier"):
	"""A By table of the suppliers listed in a child table, one row per document and supplier. The child is `s`."""
	return Breakdown(
		key, label, "text",
		rows_sql=f"""
			SELECT x.name, x.owner, x.posting_date, x.docstatus, {value_sql} AS value, x.amount, x.qty
			FROM ({base}) x INNER JOIN `tab{child}` s ON s.parent = x.name
			WHERE {value_sql} IS NOT NULL
		""",
		match_sql=f"EXISTS (SELECT 1 FROM `tab{child}` s WHERE s.parent = x.name AND {value_sql} = %(by_value)s)",
	)


_DISCUSSION_SUPPLIER = "COALESCE(NULLIF(s.supplier_name, ''), NULLIF(s.supplier, ''))"

_ALL_SOURCES = [
	Source(
		"supplier", "Supplier", "Suppliers", "Supplier", "teal", SUPPLIER, submittable=False, has_project=False,
		extras=(Column("has_address", "Address", "yesno"), Column("has_attachments", "Attachments", "yesno"),
			Column("has_bank", "Bank", "yesno"), Column("has_tax_id", "Tax ID", "yesno")),
		breakdowns=(
			_date_breakdown(),
			Breakdown("has_address", "Address", "yesno", column="has_address"),
			Breakdown("has_attachments", "Attachments", "yesno", column="has_attachments"),
			Breakdown("has_bank", "Bank", "yesno", column="has_bank"),
			Breakdown("has_tax_id", "Tax ID", "yesno", column="has_tax_id"),
		),
		note="Suppliers created in the period.",
	),
	Source(
		"material_request", "Material Request", "Material Requests", "Requested By", "amber", MATERIAL_REQUEST,
		qty_label="Total Quantity", attributed=False,
		extras=(Column("required_by", "Required By", "date"), Column("has_rfq", "RFQ", "yesno"), Column("has_po", "PO", "yesno")),
		breakdowns=(
			_date_breakdown(),
			Breakdown("status", "Status", column="status"),
			Breakdown("required_by", "Required By", "date", column="required_by"),
			Breakdown("has_rfq", "Request for Quotation", "yesno", column="has_rfq"),
			Breakdown("has_po", "Purchase Order", "yesno", column="has_po"),
		),
		project_match=_project_match("Material Request", "custom_project", "Material Request Item"),
		project_rows=_project_rows(MATERIAL_REQUEST, "Material Request", "custom_project", "Material Request Item"),
		note="Purchase requests in Pending Procurement, without service and fixed asset requests. Raised by other departments, so not tied to a buyer.",
	),
	Source(
		"purchase_order", "Purchase Order", "Purchase Orders", "Supplier", "blue", PURCHASE_ORDER,
		amount_label="Total Amount", qty_label="Total Quantity",
		extras=(Column("required_by", "Required By", "date"),),
		breakdowns=(Breakdown("title", "Supplier", column="title"), _date_breakdown(), Breakdown("status", "Status", column="status")),
		project_match=_project_match("Purchase Order", "project", "Purchase Order Item"),
		project_rows=_project_rows(PURCHASE_ORDER, "Purchase Order", "project", "Purchase Order Item", weight="c.base_amount"),
	),
	Source(
		"request_for_quotation", "Request for Quotation", "Requests for Quotation", "Suppliers", "purple", REQUEST_FOR_QUOTATION,
		qty_label="Total Quantity",
		breakdowns=(
			_child_supplier_breakdown(REQUEST_FOR_QUOTATION, "Request for Quotation Supplier", _RFQ_SUPPLIER, "Supplier"),
			_date_breakdown(), Breakdown("status", "Status", column="status"),
		),
		project_match=_project_match("Request for Quotation", None, "Request for Quotation Item", "project_name"),
		project_rows=_project_rows(REQUEST_FOR_QUOTATION, "Request for Quotation", None, "Request for Quotation Item", "project_name"),
	),
	Source(
		"supplier_quotation", "Supplier Quotation", "Supplier Quotations", "Supplier", "green", SUPPLIER_QUOTATION,
		amount_label="Total Amount", qty_label="Total Quantity",
		breakdowns=(Breakdown("title", "Supplier", column="title"), _date_breakdown(), Breakdown("status", "Status", column="status")),
		project_match=_project_match("Supplier Quotation", "project", "Supplier Quotation Item"),
		project_rows=_project_rows(SUPPLIER_QUOTATION, "Supplier Quotation", "project", "Supplier Quotation Item", weight="c.base_amount"),
	),
	Source(
		"bid_tabulation", "Bid Tabulation Discussion", "Bid Tabulation Discussions", "Suppliers", "navy", BID_TABULATION,
		has_project=False, extras=(Column("final_supplier", "Final Supplier"),),
		breakdowns=(
			_child_supplier_breakdown(BID_TABULATION, "Discussion", _DISCUSSION_SUPPLIER, "Supplier"),
			_date_breakdown(), Breakdown("status", "Status", column="status"),
			Breakdown("final_supplier", "Final Supplier", column="final_supplier"),
		),
	),
	Source(
		"blanket_order", "Blanket Order", "Blanket Orders", "Supplier", "red", BLANKET_ORDER,
		amount_label="Total Amount", qty_label="Total Quantity",
		extras=(Column("subcontracting", "Subcontracting", "yesno"), Column("po_exemption", "PO Exemption", "yesno")),
		breakdowns=(
			Breakdown("title", "Supplier", column="title"), _date_breakdown(),
			Breakdown("subcontracting", "Subcontracting", "yesno", column="subcontracting"),
			Breakdown("po_exemption", "Blanket Order PO Exemption", "yesno", column="po_exemption"),
			Breakdown("status", "Status", column="status"),
		),
		project_match=_project_match("Blanket Order", "project", "Blanket Order Item"),
		project_rows=_project_rows(BLANKET_ORDER, "Blanket Order", "project", "Blanket Order Item", weight="c.qty * c.rate"),
		note="Purchasing blanket orders. Date is the order date, or the valid-from date when there is none.",
	),
	Source(
		"po_invoice_ack", "PO Invoice Acknowledgement", "PO Invoice Acknowledgements", "Suppliers", "pink", PO_INVOICE_ACK,
		amount_label="Total Amount", qty_label="Total POs", submittable=False, has_project=False,
		extras=(Column("acknowledged", "Acknowledged", "yesno"),),
		breakdowns=(Breakdown("acknowledged", "Acknowledged", "yesno", column="acknowledged"), _date_breakdown()),
	),
	Source(
		"payment_request", "Payment Request", "Payment Requests", "Supplier", "indigo", PAYMENT_REQUEST,
		amount_label="Total Amount",
		extras=(Column("paid", "Paid", "yesno"), Column("outstanding", "Outstanding Amount", "money")),
		breakdowns=(
			Breakdown("title", "Supplier", column="title"), _date_breakdown(), Breakdown("status", "Status", column="status"),
			Breakdown("paid", "Paid", "yesno", column="paid"),
		),
		project_match=_project_match("Payment Request", "project"),
		project_rows=_project_rows(PAYMENT_REQUEST, "Payment Request", "project"),
		note="Amounts are in the currency of each request. Paid means submitted with nothing outstanding.",
	),
]
# The page is built one document type at a time. Add a key here to switch the next type on.
# Order here is the order of the cards and tabs. The definitions of all nine are ready above.
ENABLED = ("supplier", "material_request", "purchase_order", "request_for_quotation", "supplier_quotation", "bid_tabulation", "blanket_order", "po_invoice_ack", "payment_request")
SOURCES = [s for s in _ALL_SOURCES if s.key in ENABLED]
BY_KEY = {s.key: s for s in SOURCES}


def get(key):
	if key not in BY_KEY:
		frappe.throw(f"Unknown document type: {key}")
	return BY_KEY[key]
