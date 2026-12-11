"""Document summary for the side panel. Read permission is checked per document."""
import frappe
from frappe import _

# doctype -> (header fields, child table field, child fields)
LAYOUT = {
	"Purchase Invoice": (
		["supplier", "supplier_name", "posting_date", "due_date", "bill_no", "bill_date", "project", "cost_center",
			"base_grand_total", "outstanding_amount", "status"],
		"items", ["item_code", "item_name", "qty", "rate", "amount"],
	),
	"Sales Invoice": (
		["customer", "customer_name", "posting_date", "due_date", "project", "cost_center",
			"base_grand_total", "outstanding_amount", "status"],
		"items", ["item_code", "item_name", "qty", "rate", "amount"],
	),
	"Journal Entry": (
		["voucher_type", "posting_date", "cheque_no", "cheque_date", "total_debit", "total_credit", "user_remark"],
		"accounts", ["account", "party", "debit", "credit", "project"],
	),
	"Accounting Entry": (
		["naming_series", "posting_date", "tax_type", "party_type", "party", "department", "employee",
			"total_debit", "total_credit", "ref_number", "ref_date", "user_remark"],
		"accounts", ["account", "debit", "credit", "project"],
	),
	"Payment Entry": (
		["payment_type", "posting_date", "party_type", "party", "mode_of_payment", "paid_from", "paid_to",
			"paid_amount", "received_amount", "project", "reference_no", "reference_date"],
		"references", ["reference_doctype", "reference_name", "allocated_amount"],
	),
	"Expense Claim": (
		["employee", "employee_name", "department", "posting_date", "project", "status", "approval_status",
			"total_claimed_amount", "total_sanctioned_amount", "total_amount_reimbursed"],
		"expenses", ["expense_date", "expense_type", "description", "amount", "sanctioned_amount"],
	),
}
STATUS = {0: "Draft", 1: "Submitted", 2: "Cancelled"}


def get_summary(doctype, name):
	if doctype not in LAYOUT:
		frappe.throw(_("Document type {0} is not supported.").format(doctype))
	if not frappe.has_permission(doctype, "read", name):
		frappe.throw(_("You do not have permission to read this document."), frappe.PermissionError)

	header_fields, table, child_fields = LAYOUT[doctype]
	doc = frappe.get_doc(doctype, name)
	child_fields = _existing(frappe.get_meta(doc.meta.get_field(table).options), child_fields)
	return {
		"doctype": doctype,
		"name": name,
		"status": STATUS.get(doc.docstatus),
		"owner": frappe.db.get_value("User", doc.owner, "full_name") or doc.owner,
		"fields": _labelled(doc, header_fields),
		"columns": [frappe.get_meta(doc.meta.get_field(table).options).get_label(f) for f in child_fields],
		"items": [[_value(row, f) for f in child_fields] for row in doc.get(table)],
	}


def _existing(meta, fieldnames):
	return [f for f in fieldnames if meta.has_field(f)]


def _labelled(doc, fieldnames):
	pairs = [(doc.meta.get_label(f), _value(doc, f)) for f in _existing(doc.meta, fieldnames)]
	return [[label, value] for label, value in pairs if value != ""]


def _value(doc, fieldname):
	value = doc.get(fieldname)
	return "" if value is None else str(value)
