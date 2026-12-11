"""Script Report: IT Staff Performance Report.

One row per IT user. The numbers come from the same code as the Dashboard
table, so scope, permissions and counts match the page.
"""
from custom_addons.it_kpi import scope
from custom_addons.it_kpi.overview import Overview

# fieldname, label, fieldtype
NUMBER_COLUMNS = [
	("tickets_assigned", "Tickets Assigned", "Int"),
	("tickets_closed", "Tickets Closed", "Int"),
	("tickets_open", "Tickets Open", "Int"),
	("avg_days", "Avg Days to Close", "Float"),
	("tasks_assigned", "Tasks Assigned", "Int"),
	("tasks_done", "Tasks Done", "Int"),
	("tasks_overdue", "Tasks Overdue", "Int"),
	("assets_added", "Assets Added", "Int"),
	("sims_added", "SIMs Added", "Int"),
	("eval_score", "Evaluation Score", "Float"),
]


def execute(filters=None):
	return columns(), data(filters)


def columns():
	cols = [
		{"fieldname": "full_name", "label": "IT User", "fieldtype": "Data", "width": 180},
		{"fieldname": "user", "label": "User", "fieldtype": "Data", "hidden": 1},
	]
	for fieldname, label, fieldtype in NUMBER_COLUMNS:
		col = {"fieldname": fieldname, "label": label, "fieldtype": fieldtype, "width": 120}
		if fieldtype == "Float":
			col["precision"] = 2
		cols.append(col)
	cols.append({"fieldname": "places", "label": "Places", "fieldtype": "Data", "width": 220})
	return cols


def data(filters):
	ctx = scope.resolve(filters)
	rows = Overview(ctx).staff_rows()
	for row in rows:
		row["places"] = ", ".join(row["places"])
	return rows
