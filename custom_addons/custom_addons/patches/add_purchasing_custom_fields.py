"""Add the custom fields the Purchasing Staff Performance page reads. Names match the CPC bench."""
import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

FIELDS = {
	"Supplier": [
		{"fieldname": "custom_default_bank_account", "label": "Default Bank Account", "fieldtype": "Data",
			"insert_after": "custom_default_bank_name"},
	],
	"Material Request": [
		# Nothing fills this on benches without the custody employee link. The page then falls back to the owner's name.
		{"fieldname": "custom_employee_name", "label": "Employee Name", "fieldtype": "Data", "read_only": 1,
			"insert_after": "custom_project"},
		{"fieldname": "custom_emergency", "label": "Emergency", "fieldtype": "Check", "read_only": 1,
			"insert_after": "amended_from"},
	],
	"Blanket Order": [
		# Standard in newer ERPNext. This bench's version does not have it.
		{"fieldname": "project", "label": "Project", "fieldtype": "Link", "options": "Project",
			"insert_after": "supplier_name"},
		{"fieldname": "cpc_is_subcontracting", "label": "Subcontracting", "fieldtype": "Check",
			"depends_on": 'eval:doc.blanket_order_type=="Purchasing"', "insert_after": "blanket_order_po_exemption"},
	],
	"Blanket Order Item": [
		{"fieldname": "project", "label": "Project", "fieldtype": "Link", "options": "Project", "insert_after": "item_name"},
	],
	"PO Invoice Acknowledgement": [
		{"fieldname": "custom_created_by_name", "label": "Created By Name", "fieldtype": "Data", "read_only": 1,
			"in_list_view": 1, "insert_after": "created_by"},
		{"fieldname": "custom_acknowledged_on", "label": "Acknowledged On", "fieldtype": "Datetime", "read_only": 1,
			"insert_after": "acknowledgement"},
		{"fieldname": "custom_acknowledged_by_name", "label": "Acknowledged By Name", "fieldtype": "Data",
			"read_only": 1, "insert_after": "acknowledged_by"},
	],
}


def execute():
	# create_custom_fields skips a field that already exists, so a rerun is safe.
	create_custom_fields(FIELDS, ignore_validate=True)
