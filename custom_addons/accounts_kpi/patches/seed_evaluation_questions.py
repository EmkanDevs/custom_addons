"""Give the evaluation form a starting set of questions, so a manager can use it at once.

Only runs when no question exists. A System Manager can change the list in Accounts Staff Evaluation Settings.
"""
import frappe

QUESTIONS = [
	"Accuracy of postings and entries",
	"Timeliness of entries and month-end tasks",
	"Completeness of documents (party, project, references)",
	"Follow-up of drafts and pending items",
	"Compliance with accounting policies",
	"Teamwork and communication",
]


def execute():
	settings = frappe.get_single("Accounts Staff Evaluation Settings")
	if settings.questions:
		return
	for question in QUESTIONS:
		settings.append("questions", {"question": question, "is_active": 1})
	settings.save(ignore_permissions=True)
