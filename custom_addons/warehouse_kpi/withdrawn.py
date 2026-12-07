"""Validation for the custom_is_withdrawn flag on Stock Entry and Purchase Receipt."""
import frappe
from frappe import _


def prevent_submit_if_withdrawn(doc, method=None):
	"""Block submission of Draft documents marked as Withdrawn."""
	if doc.get("custom_is_withdrawn"):
		frappe.throw(
			_("Cannot submit a document marked as Withdrawn. Uncheck 'Is Withdrawn' before submitting.")
		)
