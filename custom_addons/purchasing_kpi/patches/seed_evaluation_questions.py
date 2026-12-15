"""Give the evaluation form a starting set of questions, so a manager can use it at once.

Only runs when no question exists. A System Manager can change the list in Purchasing Staff Evaluation Settings.
"""
import frappe

QUESTIONS = [
	"Completeness of supplier records (address, bank, tax ID, attachments)",
	"Accuracy of purchase documents (project, quantity, amount)",
	"Timeliness of RFQs, quotations and purchase orders",
	"Quality of bid tabulation and supplier selection",
	"Follow-up of pending requests, invoices and payments",
	"Compliance with procurement policy",
	"Teamwork and communication",
]


def execute():
	settings = frappe.get_single("Purchasing Staff Evaluation Settings")
	if settings.questions:
		return
	for question in QUESTIONS:
		settings.append("questions", {"question": question, "is_active": 1})
	settings.save(ignore_permissions=True)
