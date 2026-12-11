"""Document summary for the side panel. Read permission is checked per document."""
import frappe
from frappe import _

# doctype -> (header fields, child table field or None, child fields)
LAYOUT = {
	"Helpdesk Request": (
		["workflow_state", "custom_requested_on", "custom_it_response_date", "custom_closed_ticket_date",
			"custom_service_group", "custom_type_of_service", "custom_employee_name", "custom_priority",
			"project", "employee_id", "custom_description", "custom_feedback"],
		"state_change",
		["username", "role", "workflow_state", "modification_time"],
	),
	"Task": (
		["subject", "status", "priority", "project", "branch", "department", "exp_start_date", "exp_end_date",
			"completed_on", "progress"],
		None,
		[],
	),
	"Project": (
		["project_name", "status", "percent_complete", "expected_start_date", "expected_end_date",
			"department", "priority"],
		None,
		[],
	),
	"IT Asset Management": (
		["asset_local_code", "item_group", "item_name", "serial_number", "current_status", "location",
			"department", "supplier", "date_of_purchase_acquisition", "warranty_expiry_date", "amc_expiry_date"],
		"custom_asset_assignment",
		["name1", "department", "designation", "from_date", "to_date"],
	),
	"SIM Management": (
		["service_no", "sim_provider", "status", "location", "package_plan_name", "account_no",
			"serial_number", "custom_supplier", "date", "activated"],
		"assigned_user",
		["name1", "department", "designation", "from_date", "to_date"],
	),
	"Request New SIM": (
		["date", "employee", "full_name", "department", "reason_of_purchase", "sim_provider",
			"package_plan_name", "justification"],
		None,
		[],
	),
}

STATUS = {0: "Draft", 1: "Submitted", 2: "Cancelled"}

# Some linked doctypes are named by a number, so show their readable field instead.
TITLE_FIELDS = {"Department Service List": "service_name"}


def get_summary(doctype, name):
	if doctype not in LAYOUT:
		frappe.throw(_("Document type {0} is not supported.").format(doctype))
	if not frappe.has_permission(doctype, "read", name):
		frappe.throw(_("You do not have permission to read this document."), frappe.PermissionError)

	header_fields, table, child_fields = LAYOUT[doctype]
	doc = frappe.get_doc(doctype, name)
	return {
		"doctype": doctype,
		"name": name,
		"status": STATUS.get(doc.docstatus) if doc.meta.is_submittable else None,
		"owner": frappe.db.get_value("User", doc.owner, "full_name") or doc.owner,
		"fields": _labelled(doc, header_fields),
		"columns": _columns(doc, table, child_fields),
		"items": [[_value(row, f) for f in child_fields] for row in doc.get(table)] if table else [],
	}


def _columns(doc, table, child_fields):
	if not table:
		return []
	child_meta = frappe.get_meta(doc.meta.get_field(table).options)
	return [_label(child_meta, f) for f in child_fields]


def _labelled(doc, fieldnames):
	pairs = [(_label(doc.meta, f), _value(doc, f)) for f in fieldnames]
	return [[label, value] for label, value in pairs if value not in (None, "")]


def _label(meta, fieldname):
	return meta.get_label(fieldname) if meta.has_field(fieldname) else fieldname


def _value(doc, fieldname):
	value = doc.get(fieldname)
	if value is None:
		return ""
	field = doc.meta.get_field(fieldname)
	title_field = TITLE_FIELDS.get(field.options) if field and field.fieldtype == "Link" else None
	if title_field and value:
		value = frappe.db.get_value(field.options, value, title_field) or value
	return str(value)
