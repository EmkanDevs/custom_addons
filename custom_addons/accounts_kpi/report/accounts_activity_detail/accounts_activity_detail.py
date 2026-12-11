"""Script Report: Accounts Activity Detail.

One row per document behind a number of the Performance Report. Scope and rows come
from the same code as the Dashboard lists.
"""
import frappe
from frappe import _

from custom_addons.accounts_kpi import scope
from custom_addons.accounts_kpi.documents import Documents
from custom_addons.accounts_kpi.sources import SOURCES

ROW_LIMIT = 50000
BY_TITLE = {s.title: s for s in SOURCES}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	source = BY_TITLE.get(filters.get("activity") or SOURCES[0].title)
	if not source:
		frappe.throw(_("Unknown activity."))
	status = filters.get("status") if filters.get("status") in ("submitted", "draft") else "all"
	rows = Documents(scope.resolve(filters), source).rows(status=status, limit=ROW_LIMIT)["rows"]
	return columns(source), rows


def columns(source):
	return [
		{"fieldname": "name", "label": source.doctype, "fieldtype": "Link", "options": source.doctype, "width": 170},
		{"fieldname": "posting_date", "label": "Posting Date", "fieldtype": "Date", "width": 110},
		{"fieldname": "dimension", "label": source.by_label, "fieldtype": "Data", "width": 200},
		{"fieldname": "project", "label": "Project", "fieldtype": "Data", "width": 150},
		{"fieldname": "amount", "label": source.amount_label, "fieldtype": "Currency", "width": 140},
		{"fieldname": "status", "label": "Status", "fieldtype": "Data", "width": 100},
		{"fieldname": "owner_name", "label": "Created By", "fieldtype": "Data", "width": 170},
	]
