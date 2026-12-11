"""Create the Accounts KPI module on sites that were installed before it existed."""
import frappe


def execute():
	if frappe.db.exists("Module Def", "Accounts KPI"):
		return
	frappe.get_doc({"doctype": "Module Def", "module_name": "Accounts KPI", "app_name": "custom_addons"}).insert(
		ignore_permissions=True
	)
