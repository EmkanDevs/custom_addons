import frappe
from erpnext.stock.doctype.material_request.material_request import (
	make_stock_entry as erpnext_make_stock_entry,
)


@frappe.whitelist()
def make_stock_entry(source_name, target_doc=None):
	"""The standard Stock Entry, with the Project fetched from the Material Request."""
	target = erpnext_make_stock_entry(source_name, target_doc)
	request_project = frappe.db.get_value("Material Request", source_name, "custom_project")

	for row in target.items:
		if row.material_request == source_name and not row.project:
			row.project = request_project

	if not target.project:
		row_projects = {row.project for row in target.items if row.project}
		target.project = request_project or (row_projects.pop() if len(row_projects) == 1 else None)

	return target
