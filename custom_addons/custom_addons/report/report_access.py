import frappe
from frappe.core.doctype.custom_role.custom_role import get_custom_allowed_roles

# Roles every staff member has. A user who can open a report only through one of
# these roles sees just their own records.
SELF_SERVICE_ROLES = {"Employee", "Employee Self Service"}


def get_own_employee_if_self_service_only(report_name):
	"""Return the logged-in user's Employee ID when they can open `report_name`
	only through an employee self-service role, so the report can be limited to
	their own records.

	Returns None when the user has any other role allowed on the report (HR,
	Accounts, managers, ...): those users keep seeing all records, as before.
	Returns "" for a self-service user with no linked Employee, which matches no rows.
	"""
	if frappe.session.user == "Administrator":
		return None

	# Same role resolution as Report.is_permitted(): Custom Role overrides the report roles.
	allowed = set(get_custom_allowed_roles("report", report_name)) or set(
		frappe.get_all("Has Role", filters={"parent": report_name, "parenttype": "Report"}, pluck="role")
	)
	other_allowed_roles = allowed - SELF_SERVICE_ROLES
	if not allowed or set(frappe.get_roles()) & other_allowed_roles:
		return None

	return frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name") or ""
