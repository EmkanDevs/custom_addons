"""Purchase Receipt: install the V0.2 workflow, move Withdrawn drafts to its Withdrawn state, drop the checkbox."""
import frappe
from frappe.utils.fixtures import sync_fixtures

FIELD = "Purchase Receipt-custom_is_withdrawn"
# Roles the workflow names that a site may not have yet.
WORKFLOW_ROLES = ("Assets Manager", "Department Head")


def execute():
	_ensure_roles()
	# Fixtures normally sync after patches, but the Withdrawn update below needs the
	# workflow_state column, which only exists once the workflow is installed.
	if not frappe.db.has_column("Purchase Receipt", "workflow_state"):
		sync_fixtures("custom_addons")
	if frappe.db.has_column("Purchase Receipt", "custom_is_withdrawn"):
		# Fixtures sync after patches, so a site whose Purchase Receipt already has the
		# workflow_state column may not have the Withdrawn state yet. Create it here so the
		# update below always runs before the checkbox is dropped. The fixture sync keeps it.
		_ensure_withdrawn_state()
		frappe.db.sql(
			"""UPDATE `tabPurchase Receipt` SET workflow_state = 'Withdrawn'
			WHERE docstatus = 0 AND IFNULL(custom_is_withdrawn, 0) = 1"""
		)
	if frappe.db.exists("Custom Field", FIELD):
		frappe.delete_doc("Custom Field", FIELD, force=1)


def _ensure_roles():
	for role in WORKFLOW_ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role}).insert(ignore_permissions=True)


def _ensure_withdrawn_state():
	if not frappe.db.exists("Workflow State", "Withdrawn"):
		frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": "Withdrawn"}).insert(
			ignore_permissions=True
		)
