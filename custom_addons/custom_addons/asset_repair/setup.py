"""Schema for automatic Asset Repair from Material Issue.

Idempotent: safe to run on every migrate. Adds no field to Stock Entry and no
checkbox for the storekeeper.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import (
	make_dimension_in_accounting_doctypes,
)

MODULE = "Custom Addons"
MANAGED = "doc.custom_from_material_issue"

CUSTOM_FIELDS = {
	"Asset Repair": [
		{
			"fieldname": "custom_material_issue_section",
			"fieldtype": "Section Break",
			"label": "Material Issue Details",
			"insert_after": "project",
			"depends_on": f"eval:{MANAGED}",
			"module": MODULE,
		},
		{
			"fieldname": "custom_material_issue_details",
			"fieldtype": "Table",
			"label": "Material Issue Details",
			"options": "Repair Material Issue",
			"insert_after": "custom_material_issue_section",
			"read_only": 1,
			"no_copy": 1,
			"allow_on_submit": 0,
			"module": MODULE,
		},
		{
			"fieldname": "custom_total_spare_parts_cost",
			"fieldtype": "Currency",
			"label": "Total Spare Parts Cost",
			"options": "Company:company:default_currency",
			"insert_after": "repair_cost",
			"read_only": 1,
			"no_copy": 1,
			"depends_on": f"eval:{MANAGED}",
			"description": "Outgoing stock value of the linked Material Issues.",
			"module": MODULE,
		},
		{
			"fieldname": "custom_service_cost",
			"fieldtype": "Currency",
			"label": "Service Cost",
			"options": "Company:company:default_currency",
			"insert_after": "custom_total_spare_parts_cost",
			"read_only": 1,
			"no_copy": 1,
			"depends_on": f"eval:{MANAGED}",
			"description": "Expense from the linked Purchase Invoice.",
			"module": MODULE,
		},
		{
			"fieldname": "custom_from_material_issue",
			"fieldtype": "Check",
			"label": "Created from Material Issue",
			"insert_after": "custom_service_cost",
			"read_only": 1,
			"hidden": 1,
			"no_copy": 1,
			"default": "0",
			"module": MODULE,
		},
	]
}

# (field, property, value, property_type). Each one keeps the native condition and
# adds the automatic case, so manual repairs look exactly as before.
PROPERTY_SETTERS = [
	("stock_consumption", "depends_on", f"eval:!doc.__islocal && !{MANAGED}", "Code"),
	("capitalize_repair_cost", "depends_on", f"eval:!doc.__islocal && !{MANAGED}", "Code"),
	# On an automatic repair, Repair Cost includes the issued spare parts, so a
	# completed repair with parts only needs no Purchase Invoice.
	(
		"purchase_invoice",
		"mandatory_depends_on",
		f"eval:doc.repair_status == 'Completed' && doc.repair_cost > 0 && !{MANAGED}",
		"Code",
	),
]


def execute():
	ensure_asset_dimension()
	create_custom_fields(CUSTOM_FIELDS, update=True)
	for fieldname, prop, value, property_type in PROPERTY_SETTERS:
		make_property_setter(
			"Asset Repair",
			fieldname,
			prop,
			value,
			property_type,
			validate_fields_for_doctype=False,
			is_system_generated=False,
		)
	add_indexes()
	frappe.clear_cache(doctype="Asset Repair")


def ensure_asset_dimension():
	"""The automation reads the Asset from Stock Entry. Make Asset an Accounting
	Dimension, so the field exists there and on the accounting documents."""
	name = frappe.db.get_value("Accounting Dimension", {"document_type": "Asset"})
	if name:
		dimension = frappe.get_doc("Accounting Dimension", name)
	else:
		dimension = frappe.get_doc({"doctype": "Accounting Dimension", "document_type": "Asset"}).insert(
			ignore_permissions=True
		)
	# Create the fields now: ERPNext only queues them on insert.
	make_dimension_in_accounting_doctypes(doc=dimension)


def add_indexes():
	# One visible link per issue per repair, enforced by the database.
	frappe.db.add_unique(
		"Repair Material Issue",
		["parent", "stock_entry"],
		constraint_name="unique_parent_stock_entry",
	)
	# Open-repair lookup used under lock on every qualifying issue.
	frappe.db.add_index(
		"Asset Repair",
		["company", "asset", "project", "docstatus"],
		index_name="open_repair_lookup",
	)
