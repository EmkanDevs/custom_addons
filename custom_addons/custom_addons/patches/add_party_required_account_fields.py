import frappe

FLAG = "custom_party_required_employee"
TYPE = "custom_required_party_type"

# One-time seed from the previously hard-coded lists (this bench's accounts).
# After this patch the Account master is the only source of truth.
_NUMBERS = ("1158101", "1159000", "1159104", "1159102")
_NAMES = (
	"petty cash (business advance)", "employee loans", "employee other deduction",
	"employee other deductions", "employee loans (e.o.s)", "employee loan (e.o.s)",
	"mega employee loan",
)
_DESC = "If checked, Journal Entry rows using this account must have a Party of the Required Party Type."


def execute():
	if not frappe.db.exists("Custom Field", f"Account-{FLAG}"):
		frappe.get_doc({
			"doctype": "Custom Field", "dt": "Account", "module": "Custom Addons",
			"fieldname": FLAG, "label": "Require Party in Journal Entry", "fieldtype": "Check",
			"default": "0", "insert_after": "account_type", "description": _DESC,
		}).insert(ignore_permissions=True)
	if not frappe.db.exists("Custom Field", f"Account-{TYPE}"):
		frappe.get_doc({
			"doctype": "Custom Field", "dt": "Account", "module": "Custom Addons",
			"fieldname": TYPE, "label": "Required Party Type", "fieldtype": "Link",
			"options": "Party Type", "insert_after": FLAG,
			"depends_on": f"eval:doc.{FLAG}", "mandatory_depends_on": f"eval:doc.{FLAG}",
		}).insert(ignore_permissions=True)
	frappe.clear_cache(doctype="Account")
	frappe.db.commit()

	for acc in frappe.get_all(
		"Account", filters={"is_group": 0}, fields=["name", "account_number", "account_name", FLAG]
	):
		if acc.get(FLAG):
			continue
		lname = (acc.account_name or "").strip().lower()
		if (acc.account_number or "") in _NUMBERS or any(n in lname for n in _NAMES):
			frappe.db.set_value("Account", acc.name, {FLAG: 1, TYPE: "Employee"}, update_modified=False)
