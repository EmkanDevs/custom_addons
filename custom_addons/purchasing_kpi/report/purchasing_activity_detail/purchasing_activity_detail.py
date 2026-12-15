"""Script Report: Purchasing Activity Detail.

One row per document behind a number of the Performance Report. Scope and rows come
from the same code as the Dashboard lists.
"""
import frappe
from frappe import _

from custom_addons.purchasing_kpi import scope
from custom_addons.purchasing_kpi.documents import Documents
from custom_addons.purchasing_kpi.sources import SOURCES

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


FIELD_TYPE = {"date": "Date", "money": "Currency", "qty": "Float"}
WIDTH = {"title": 220, "project": 150, "owner_name": 170, "status": 130}


def columns(source):
	cols = [
		{"fieldname": "name", "label": source.doctype, "fieldtype": "Link", "options": source.doctype, "width": 170},
		{"fieldname": "posting_date", "label": "Date", "fieldtype": "Date", "width": 110},
	]
	for c in source.list_columns():
		cols.append({"fieldname": c.key, "label": c.label, "fieldtype": FIELD_TYPE.get(c.kind, "Data"), "width": WIDTH.get(c.key, 120)})
	return cols
