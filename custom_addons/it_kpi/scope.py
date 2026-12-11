"""Filter and permission resolution for the IT Staff Performance page.

Call `resolve` first in every API. The UI only hides things; this enforces.
"""
import json

import frappe
from frappe import _
from frappe.utils import date_diff, getdate, nowdate

from custom_addons.it_kpi import company

# Existing Support roles gate access to the page. Change them here only.
STAFF_ROLE = "IT Support User"
MANAGER_ROLE = "IT Support Manager"
# The IT team is the staff role holders plus the Employee department (see `it_team`).
IT_DEPARTMENT_LABELS = ("Information Technology", "IT")
MAX_RANGE_DAYS = 366

# The IT team is every user holding the staff role, plus active employees of an IT department.
_TEAM_SQL = """
	SELECT hr.parent FROM `tabHas Role` hr
		WHERE hr.role = %(role)s AND hr.parenttype = 'User' AND hr.parent NOT IN ('Administrator', 'Guest')
	UNION
	SELECT e.user_id FROM `tabEmployee` e
		WHERE e.status = 'Active' AND e.department IN %(departments)s AND IFNULL(e.user_id, '') != ''
"""


def it_departments():
	"""IT Department records on this site, found by department name (the record id may carry a company suffix).

	Sub-departments of an IT department count too. Returns a tuple that is safe in an SQL IN clause.
	"""
	found = set(frappe.get_all("Department", filters={"department_name": ["in", IT_DEPARTMENT_LABELS]}, pluck="name"))
	for name in list(found):
		bounds = frappe.db.get_value("Department", name, ["lft", "rgt"])
		if bounds and bounds[0] and bounds[1]:
			found |= set(frappe.get_all("Department", filters={"lft": [">", bounds[0]], "rgt": ["<", bounds[1]]}, pluck="name"))
	return tuple(sorted(found)) or ("",)


@frappe.whitelist()
def get_it_users_query(doctype, txt, searchfield, start, page_len, filters, as_dict=False):
	"""Link query for the IT user filter: the IT team (see `it_team`)."""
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
		{
			"txt": f"%{txt}%",
			"start": start,
			"page_len": page_len,
			"departments": it_departments(),
			"role": STAFF_ROLE,
		},
		as_dict=as_dict,
	)


def resolve(filters=None):
	"""Return the validated filters and the IT users the caller may see."""
	filters = _parse(filters)
	_set_date_range(filters)
	for field in ("project", "location"):
		filters[field] = str(filters.get(field) or "").strip() or None
	company.normalise(filters)

	roles = frappe.get_roles()
	is_manager = MANAGER_ROLE in roles or "System Manager" in roles
	# "View as IT User" only narrows to own records, so any role may ask for it.
	own_view = filters.get("view_as") == "IT User"
	staff_only = (STAFF_ROLE in roles and not is_manager) or own_view

	if staff_only:
		allowed_users = [frappe.session.user]
		filters.it_user = frappe.session.user
	else:
		allowed_users = it_team()

	if filters.get("it_user") and filters.it_user not in allowed_users:
		frappe.throw(_("You cannot view data for this user."), frappe.PermissionError)

	return {
		"filters": filters,
		"is_manager": is_manager,
		"staff_only": staff_only,
		"allowed_users": allowed_users,
	}


def users_in_scope(ctx):
	"""The users the page reports on: one if picked, else everyone allowed."""
	picked = ctx["filters"].get("it_user")
	return [picked] if picked else ctx["allowed_users"]


def full_names(users):
	"""Map each user id to a tidy full name. Falls back to the id."""
	users = list(users)
	if not users:
		return {}
	rows = frappe.get_all(
		"User", filters={"name": ("in", users)}, fields=["name", "full_name"], as_list=True
	)
	names = {name: " ".join((full or "").split()) for name, full in rows}
	return {user: names.get(user) or user for user in users}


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


def it_team():
	"""Enabled users who hold the staff role, plus active IT department employees with a user."""
	return frappe.db.sql_list(
		f"""
		SELECT u.name FROM `tabUser` u
		WHERE u.enabled = 1 AND u.name IN ({_TEAM_SQL})
		""",
		{"departments": it_departments(), "role": STAFF_ROLE},
	)
