"""Script Report: IT Activity Detail.

One row per record behind a number of the Performance Report: tickets, tasks,
assets or SIMs. Scope and rows come from the same code as the Dashboard lists.
"""
import frappe
from frappe import _

from custom_addons.it_kpi import scope
from custom_addons.it_kpi.inventory import Assets, Sims
from custom_addons.it_kpi.tasks import Tasks
from custom_addons.it_kpi.tickets import Tickets

ROW_LIMIT = 50000

# activity -> (group, scope used by the list)
ACTIVITIES = {
	"Tickets Raised": ("tickets", "raised"),
	"Tickets Closed": ("tickets", "closed"),
	"Tickets Open": ("tickets", "open"),
	"Tasks Started": ("tasks", "started"),
	"Tasks Done": ("tasks", "done"),
	"Tasks Overdue": ("tasks", "overdue"),
	"Assets Added": ("assets", "added"),
	"SIMs Added": ("sims", "added"),
}


def col(fieldname, label, fieldtype="Data", width=130, options=None):
	out = {"fieldname": fieldname, "label": label, "fieldtype": fieldtype, "width": width}
	if options:
		out["options"] = options
	return out


COLUMNS = {
	"tickets": [
		col("name", "Ticket", "Link", 140, "Helpdesk Request"), col("raised_on", "Raised On", "Datetime"),
		col("requester", "Requested By", width=170), col("service_group", "Service Group"),
		col("service_type", "Service Type", width=170), col("status", "Status"),
		col("assignees", "Assigned To", width=170), col("closed_on", "Closed On", "Datetime"),
		col("days_to_close", "Days to Close", "Float", 100),
	],
	"tasks": [
		col("name", "Task", "Link", 120, "Task"), col("subject", "Subject", width=220),
		col("project", "Project", "Link", 140, "Project"), col("assignees", "Assigned To", width=170),
		col("status", "Status"), col("priority", "Priority", width=90), col("start_on", "From", "Date"),
		col("exp_end_date", "To", "Date"), col("done_on", "Done On", "Date"),
	],
	"assets": [
		col("name", "Asset", "Link", 140, "IT Asset Management"), col("type", "Type"),
		col("detail", "Details", width=220), col("status", "Status"), col("location", "Location"),
		col("holder", "Current Holder", width=170), col("added_by_name", "Added By", width=150),
		col("creation", "Added On", "Datetime"),
	],
	"sims": [
		col("name", "SIM", "Link", 120, "SIM Management"), col("label", "Service No"), col("type", "Provider"),
		col("detail", "Package Plan", width=150), col("status", "Status"), col("location", "Location"),
		col("holder", "Current Holder", width=170), col("added_by_name", "Added By", width=150),
		col("creation", "Added On", "Datetime"),
	],
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	activity = filters.get("activity") or "Tickets Raised"
	if activity not in ACTIVITIES:
		frappe.throw(_("Unknown activity."))
	group, list_scope = ACTIVITIES[activity]
	ctx = scope.resolve(filters)
	return COLUMNS[group], _rows(group, list_scope, ctx)


def _rows(group, list_scope, ctx):
	if group == "tickets":
		return Tickets(ctx).rows(scope=list_scope, limit=ROW_LIMIT)["rows"]
	if group == "tasks":
		return Tasks(ctx).rows(kind="all", scope=list_scope, limit=ROW_LIMIT)["rows"]
	stats = Assets(ctx) if group == "assets" else Sims(ctx)
	return stats.rows(scope=list_scope, limit=ROW_LIMIT)["rows"]
