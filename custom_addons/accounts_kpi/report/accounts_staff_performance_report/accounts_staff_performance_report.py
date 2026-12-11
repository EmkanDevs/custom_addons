"""Script Report: Accounts Staff Performance Report.

One row per accountant. The numbers come from the same code as the Dashboard
table, so scope, permissions and counts match the page.
"""
from custom_addons.accounts_kpi import scope
from custom_addons.accounts_kpi.overview import Overview
from custom_addons.accounts_kpi.sources import SOURCES


def execute(filters=None):
	return columns(), data(filters)


def columns():
	cols = [
		{"fieldname": "full_name", "label": "Accountant", "fieldtype": "Data", "width": 180},
		{"fieldname": "user", "label": "User", "fieldtype": "Data", "hidden": 1},
	]
	for s in SOURCES:
		# The count column carries the document type title. The JS uses it to open the Activity Detail report.
		cols.append({"fieldname": f"{s.key}_docs", "label": s.title, "fieldtype": "Int", "width": 130})
		cols.append({"fieldname": f"{s.key}_amount", "label": f"{s.title} {s.amount_label}", "fieldtype": "Currency", "width": 160})
	cols.append({"fieldname": "total_docs", "label": "Total Documents", "fieldtype": "Int", "width": 130})
	cols.append({"fieldname": "total_drafts", "label": "Drafts", "fieldtype": "Int", "width": 90})
	cols.append({"fieldname": "cancelled", "label": "Cancelled", "fieldtype": "Int", "width": 90})
	cols.append({"fieldname": "no_project", "label": "No Project", "fieldtype": "Int", "width": 100})
	cols.append({"fieldname": "avg_days", "label": "Avg Days to Submit", "fieldtype": "Float", "precision": 1, "width": 130})
	cols.append({"fieldname": "eval_score", "label": "Evaluation Score", "fieldtype": "Float", "precision": 2, "width": 130})
	return cols


def data(filters):
	rows = Overview(scope.resolve(filters)).staff_rows()
	return [_flat(r) for r in rows]


def _flat(row):
	out = {k: row[k] for k in ("user", "full_name", "total_docs", "total_drafts", "cancelled", "no_project", "avg_days", "eval_score")}
	for key, counts in row["types"].items():
		out[f"{key}_docs"] = counts["docs"]
		out[f"{key}_amount"] = counts["amount"]
	return out
