"""Add a Branch field to Task. Empty means a CPC task, filled means a non-CPC company task."""
import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	if frappe.get_meta("Task").has_field("branch"):
		return
	create_custom_fields(
		{
			"Task": [
				{
					"fieldname": "branch",
					"label": "Branch",
					"fieldtype": "Link",
					"options": "Branch",
					"insert_after": "department",
					"description": "Leave empty for a CPC task. Fill it for a task of another company.",
				}
			]
		}
	)
