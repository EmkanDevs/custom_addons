import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


# Indexes used by the TASK42007 report and page queries. Without them the range filter on
# Timesheet Detail.from_time, the employee filter on Timesheet and the MR Status Details joins
# still read whole tables.
INDEXES = [
	("Timesheet Detail", "from_time"),
	("Timesheet", "employee"),
	("Request for Quotation Item", "material_request"),
	("Supplier Quotation Item", "request_for_quotation"),
]


def execute():
	for doctype, fieldname in INDEXES:
		# search_index = 1 keeps the index on later migrates (schema sync drops single-column
		# indexes on fields that are not marked search_index).
		make_property_setter(
			doctype,
			fieldname,
			property="search_index",
			value="1",
			property_type="Check",
			for_doctype=False,
			validate_fields_for_doctype=False,
		)
		frappe.db.add_index(doctype, [fieldname])
