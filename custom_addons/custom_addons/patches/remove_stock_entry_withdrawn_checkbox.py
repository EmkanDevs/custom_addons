"""Stock Entry no longer has a Withdrawn marker: drop the checkbox. Old withdrawn drafts become plain drafts."""
import frappe

FIELD = "Stock Entry-custom_is_withdrawn"


def execute():
	if frappe.db.exists("Custom Field", FIELD):
		frappe.delete_doc("Custom Field", FIELD, force=1)
