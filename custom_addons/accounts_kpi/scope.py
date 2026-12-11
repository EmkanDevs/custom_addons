"""Filter and permission resolution for the Accounts Staff Performance page.

Call `resolve` first in every API. The UI only hides things; this enforces.
"""
import json

import frappe
from frappe import _
from frappe.utils import date_diff, getdate, nowdate

# Standard ERPNext roles gate the page. Change them here only.
STAFF_ROLE = "Accounts User"
MANAGER_ROLE = "Accounts Manager"
# The own-records view a manager may switch to.
STAFF_VIEW = "Accounts User"
# The team is the active employees of these departments (and their sub-departments) who have a user.
DEPARTMENT_LABELS = ("Finance", "Accounts", "Accounting")
MAX_RANGE_DAYS = 366

_TEAM_SQL = """
	SELECT e.user_id FROM `tabEmployee` e
	WHERE e.status = 'Active' AND e.department IN %(departments)s AND IFNULL(e.user_id, '') != ''
"""


def resolve(filters=None):
	"""Return the validated filters and the users the caller may see."""
	filters = _parse(filters)
	_set_date_range(filters)
	filters.project = str(filters.get("project") or "").strip() or None

	roles = frappe.get_roles()
	is_manager = MANAGER_ROLE in roles or "System Manager" in roles
	# "View as Accounts User" only narrows to own records, so any role may ask for it.
	staff_only = not is_manager or filters.get("view_as") == STAFF_VIEW

	if staff_only:
		allowed_users = [frappe.session.user]
		filters.accountant = frappe.session.user
	else:
		allowed_users = team()

	if filters.get("accountant") and filters.accountant not in allowed_users:
		frappe.throw(_("You cannot view data for this user."), frappe.PermissionError)

	return {"filters": filters, "is_manager": is_manager, "staff_only": staff_only, "allowed_users": allowed_users}


def users_in_scope(ctx):
	"""The users the page reports on: one if picked, else everyone allowed."""
	picked = ctx["filters"].get("accountant")
	return [picked] if picked else ctx["allowed_users"]


def full_names(users):
	"""Map each user id to a tidy full name. Falls back to the id."""
	users = list(users)
	if not users:
		return {}
	rows = frappe.get_all("User", filters={"name": ("in", users)}, fields=["name", "full_name"], as_list=True)
	names = {name: " ".join((full or "").split()) for name, full in rows}
	return {user: names.get(user) or user for user in users}


def team():
	"""Enabled users who are active employees of an accounts department."""
	return frappe.db.sql_list(
		f"SELECT u.name FROM `tabUser` u WHERE u.enabled = 1 AND u.name IN ({_TEAM_SQL})",
		{"departments": departments()},
	)


@frappe.whitelist()
def get_team_users_query(doctype, txt, searchfield, start, page_len, filters, as_dict=False):
	"""Link query for the Accountant filter."""
	return frappe.db.sql(
		f"""
		SELECT u.name, u.full_name
		FROM `tabUser` u
		WHERE u.enabled = 1
			AND u.name IN ({_TEAM_SQL})
			AND (u.name LIKE %(txt)s OR u.full_name LIKE %(txt)s)
		ORDER BY u.full_name ASC
		LIMIT %(start)s, %(page_len)s
		""",
		{"txt": f"%{txt}%", "start": start, "page_len": page_len, "departments": departments()},
		as_dict=as_dict,
	)


def departments():
	"""Accounts Department records, found by department name (the record id may carry a company suffix).

	Returns a tuple that is safe in an SQL IN clause.
	"""
	found = set(frappe.get_all("Department", filters={"department_name": ["in", DEPARTMENT_LABELS]}, pluck="name"))
	for name in list(found):
		bounds = frappe.db.get_value("Department", name, ["lft", "rgt"])
		if bounds and bounds[0] and bounds[1]:
			found |= set(frappe.get_all("Department", filters={"lft": [">", bounds[0]], "rgt": ["<", bounds[1]]}, pluck="name"))
	return tuple(sorted(found)) or ("",)


def _parse(filters):
	if isinstance(filters, str):
		filters = json.loads(filters)
	return frappe._dict(filters or {})


def _set_date_range(filters):
	from_date, to_date = filters.get("from_date"), filters.get("to_date")
	if not from_date or not to_date:
		today = getdate(nowdate())
		from_date, to_date = today.replace(day=1), today
	filters.from_date = str(getdate(from_date))
	filters.to_date = str(getdate(to_date))

	if getdate(filters.from_date) > getdate(filters.to_date):
		frappe.throw(_("From Date cannot be after To Date."))
	if date_diff(filters.to_date, filters.from_date) > MAX_RANGE_DAYS:
		frappe.throw(_("Date range cannot exceed {0} days.").format(MAX_RANGE_DAYS))
