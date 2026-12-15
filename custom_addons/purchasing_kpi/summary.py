"""Document summary for the side panel. Read permission is checked per document."""
import frappe
from frappe import _

# doctype -> (header fields, child table field or None, child fields)
LAYOUT = {
	"Supplier": (
		["supplier_name", "supplier_group", "supplier_type", "country", "custom_cr_number", "tax_id", "tax_category",
			"default_currency", "custom_default_bank_name", "custom_default_bank_account", "custom_default_iban_no",
			"supplier_primary_address", "payment_terms", "disabled", "on_hold"],
		None, [],
	),
	"Material Request": (
		["material_request_type", "transaction_date", "schedule_date", "custom_project", "custom_employee_name",
			"workflow_state", "status", "per_ordered", "custom_emergency"],
		"items", ["item_code", "item_name", "qty", "uom", "project", "schedule_date"],
	),
	"Purchase Order": (
		["supplier", "supplier_name", "transaction_date", "schedule_date", "project", "total_qty", "base_grand_total",
			"status", "workflow_state", "per_received", "per_billed"],
		"items", ["item_code", "item_name", "qty", "rate", "amount", "project"],
	),
	"Request for Quotation": (
		["transaction_date", "schedule_date", "status", "workflow_state", "vendor"],
		"items", ["item_code", "item_name", "qty", "project_name", "material_request"],
	),
	"Supplier Quotation": (
		["supplier", "supplier_name", "transaction_date", "valid_till", "project", "total_qty", "base_grand_total",
			"status", "workflow_state", "quotation_number"],
		"items", ["item_code", "item_name", "qty", "rate", "amount", "project"],
	),
	"Bid Tabulation Discussion": (
		["request_for_quotation", "material_request", "supplier_quotation", "final_supplier", "reason"],
		"discussion", ["supplier_name", "user_name", "reason", "selected_supplier"],
	),
	"Blanket Order": (
		["blanket_order_type", "supplier", "supplier_name", "project", "order_date", "from_date", "to_date",
			"cpc_is_subcontracting", "blanket_order_po_exemption", "workflow_state"],
		"items", ["item_code", "item_name", "qty", "rate", "ordered_qty", "project"],
	),
	"PO Invoice Acknowledgement": (
		["created_by", "custom_created_by_name", "acknowledgement", "acknowledged_by",
			"custom_acknowledged_by_name", "custom_acknowledged_on"],
		"po_acknowledgement", ["purchase_order", "supplier_name", "total_amount", "supplier_invoice_no", "supplier_invoice_date"],
	),
	"Payment Request": (
		["payment_request_type", "transaction_date", "party_type", "party", "party_name", "reference_doctype",
			"reference_name", "mode_of_payment", "grand_total", "outstanding_amount", "currency", "status",
			"workflow_state", "project"],
		None, [],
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
	child_meta = frappe.get_meta(doc.meta.get_field(table).options) if table else None
	child_fields = _existing(child_meta, child_fields) if table else []
	return {
		"doctype": doctype,
		"name": name,
		# A type that cannot be submitted has no document status worth showing.
		"status": STATUS.get(doc.docstatus) if doc.meta.is_submittable else None,
		"owner": frappe.db.get_value("User", doc.owner, "full_name") or doc.owner,
		"fields": _labelled(doc, header_fields),
		"columns": [child_meta.get_label(f) for f in child_fields],
		"items": [[_value(row, f) for f in child_fields] for row in doc.get(table)] if table else [],
	}


def _existing(meta, fieldnames):
	return [f for f in fieldnames if meta.has_field(f)]


def _labelled(doc, fieldnames):
	pairs = [(doc.meta.get_label(f), _value(doc, f)) for f in _existing(doc.meta, fieldnames)]
	return [[label, value] for label, value in pairs if value != ""]


def _value(doc, fieldname):
	value = doc.get(fieldname)
	return "" if value is None else str(value)
