"""The six document types the Accounts team works on, each as one SQL that returns the same columns.

Columns: name, owner, creation, modified, posting_date, docstatus, dimension, project, amount.
- dimension is the "By" value of the type (supplier, customer, entry type ...).
- project is a header project, or for lines-based types the projects of the lines joined with commas. NULL means none.
- amount is in company currency.
`project_match` tells if a document touches a project. `project_rows` gives one row per document and project,
with the amount that belongs to that project, for the By Project table.
SQL here is fixed text. User input only travels as query parameters.
"""
from dataclasses import dataclass

import frappe

NO_PROJECT = "No project"
NOT_SET = "Not set"


@dataclass(frozen=True)
class Source:
	key: str
	doctype: str
	title: str  # plural, for cards and tabs
	by_label: str  # what the By table is called
	amount_label: str
	colour: str
	base: str
	project_match: str  # SQL with x = a row of base and %(project)s or %(proj)s as `{param}`
	no_project_match: str  # a document counts under "No project" when it has a header project missing, or a line without one
	project_rows: str

	def match(self, param):
		return self.project_match.replace("{param}", param)


def _header_project_rows(base):
	return f"""
		SELECT x.name, x.owner, x.posting_date, x.docstatus, COALESCE(x.project, '{NO_PROJECT}') AS project, x.amount
		FROM ({base}) x
	"""


def _line_project_rows(base, table, amount_sql):
	return f"""
		SELECT x.name, x.owner, x.posting_date, x.docstatus, COALESCE(NULLIF(c.project, ''), '{NO_PROJECT}') AS project,
			SUM({amount_sql}) AS amount
		FROM ({base}) x INNER JOIN `tab{table}` c ON c.parent = x.name
		GROUP BY x.name, x.owner, x.posting_date, x.docstatus, project
	"""


def _line_projects(table):
	"""The distinct projects of a document's lines, as one text."""
	return f"""(SELECT GROUP_CONCAT(DISTINCT c.project ORDER BY c.project SEPARATOR ', ') FROM `tab{table}` c
		WHERE c.parent = t.name AND IFNULL(c.project, '') != '')"""


def _line_match(table):
	return f"EXISTS (SELECT 1 FROM `tab{table}` c WHERE c.parent = x.name AND c.project = %({{param}})s)"


HEADER_MATCH = "x.project = %({param})s"
HEADER_NO_PROJECT = "x.project IS NULL"


def _line_no_project(table):
	return f"EXISTS (SELECT 1 FROM `tab{table}` c WHERE c.parent = x.name AND IFNULL(c.project, '') = '')"

PURCHASE_INVOICE = f"""
	SELECT t.name, t.owner, t.creation, t.modified, t.posting_date, t.docstatus,
		COALESCE(NULLIF(t.supplier_name, ''), NULLIF(t.supplier, ''), '{NOT_SET}') AS dimension,
		NULLIF(t.project, '') AS project, t.base_grand_total AS amount
	FROM `tabPurchase Invoice` t
"""
SALES_INVOICE = f"""
	SELECT t.name, t.owner, t.creation, t.modified, t.posting_date, t.docstatus,
		COALESCE(NULLIF(t.customer_name, ''), NULLIF(t.customer, ''), '{NOT_SET}') AS dimension,
		NULLIF(t.project, '') AS project, t.base_grand_total AS amount
	FROM `tabSales Invoice` t
"""
JOURNAL_ENTRY = f"""
	SELECT t.name, t.owner, t.creation, t.modified, t.posting_date, t.docstatus,
		COALESCE(NULLIF(t.voucher_type, ''), '{NOT_SET}') AS dimension,
		{_line_projects("Journal Entry Account")} AS project, t.total_debit AS amount
	FROM `tabJournal Entry` t
"""
# The doctype has no entry type field. The naming series says what the entry is for.
# No LIKE with a percent sign here: the query runs with parameters, where a percent sign is special.
ACCOUNTING_ENTRY = f"""
	SELECT t.name, t.owner, t.creation, t.modified, t.posting_date, t.docstatus,
		CASE WHEN LEFT(t.naming_series, 7) = 'ACC-PAY' THEN 'Payment' WHEN LEFT(t.naming_series, 7) = 'ACC-EXP' THEN 'Expense'
			WHEN LEFT(t.naming_series, 7) = 'ACC-INC' THEN 'Income' ELSE COALESCE(NULLIF(t.naming_series, ''), '{NOT_SET}') END AS dimension,
		{_line_projects("Accounting Entry Detail")} AS project,
		COALESCE(NULLIF(t.total_debit_company_currency, 0), t.total_debit) AS amount
	FROM `tabAccounting Entry` t
"""
PAYMENT_ENTRY = f"""
	SELECT t.name, t.owner, t.creation, t.modified, t.posting_date, t.docstatus,
		COALESCE(NULLIF(t.payment_type, ''), '{NOT_SET}') AS dimension,
		NULLIF(t.project, '') AS project, COALESCE(NULLIF(t.base_paid_amount, 0), t.paid_amount) AS amount
	FROM `tabPayment Entry` t
"""
EXPENSE_CLAIM = f"""
	SELECT t.name, t.owner, t.creation, t.modified, t.posting_date, t.docstatus,
		COALESCE(NULLIF(t.department, ''), '{NOT_SET}') AS dimension,
		NULLIF(t.project, '') AS project, t.total_amount_reimbursed AS amount
	FROM `tabExpense Claim` t
"""

SOURCES = [
	Source("purchase_invoice", "Purchase Invoice", "Purchase Invoices", "Supplier", "Total Amount", "blue",
		PURCHASE_INVOICE, HEADER_MATCH, HEADER_NO_PROJECT, _header_project_rows(PURCHASE_INVOICE)),
	Source("sales_invoice", "Sales Invoice", "Sales Invoices", "Customer", "Total Amount", "green",
		SALES_INVOICE, HEADER_MATCH, HEADER_NO_PROJECT, _header_project_rows(SALES_INVOICE)),
	Source("journal_entry", "Journal Entry", "Journal Entries", "Entry Type", "Total Amount", "purple",
		JOURNAL_ENTRY, _line_match("Journal Entry Account"), _line_no_project("Journal Entry Account"),
		_line_project_rows(JOURNAL_ENTRY, "Journal Entry Account", "c.debit")),
	Source("accounting_entry", "Accounting Entry", "Accounting Entries", "Entry Type", "Total Amount", "teal",
		ACCOUNTING_ENTRY, _line_match("Accounting Entry Detail"), _line_no_project("Accounting Entry Detail"),
		_line_project_rows(ACCOUNTING_ENTRY, "Accounting Entry Detail",
			"COALESCE(NULLIF(c.debit_in_company_currency, 0), c.debit)")),
	Source("payment_entry", "Payment Entry", "Payment Entries", "Payment Type", "Paid Amount", "amber",
		PAYMENT_ENTRY, HEADER_MATCH, HEADER_NO_PROJECT, _header_project_rows(PAYMENT_ENTRY)),
	Source("expense_claim", "Expense Claim", "Expense Claims", "Department", "Paid Amount", "red",
		EXPENSE_CLAIM, HEADER_MATCH, HEADER_NO_PROJECT, _header_project_rows(EXPENSE_CLAIM)),
]
BY_KEY = {s.key: s for s in SOURCES}


def get(key):
	if key not in BY_KEY:
		frappe.throw(f"Unknown document type: {key}")
	return BY_KEY[key]
