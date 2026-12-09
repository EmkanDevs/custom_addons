import frappe
from frappe import _

from erpnext.stock.report.stock_ageing.stock_ageing import execute as core_execute

ITEM_GROUP_LEVELS = ("l1", "l2", "l3")

# Positions in the core report row and column list.
ITEM_CODE_INDEX = 0
ITEM_NAME_INDEX = 1
DESCRIPTION_INDEX = 2
ITEM_GROUP_INDEX = 3


def execute(filters=None):
	"""Core Stock Ageing with Item Group L1, L2 and L3 added after Item Name.

	All ageing logic runs in the core report. Only columns and rows are rearranged here, so the
	chart and the totals stay exactly the same as core.
	"""
	columns, data, message, chart = core_execute(filters)

	item_group_levels = get_item_group_levels([row[ITEM_CODE_INDEX] for row in data])
	columns = get_columns(columns)
	data = [get_row(row, item_group_levels.get(row[ITEM_CODE_INDEX], {})) for row in data]

	return columns, data, message, chart


def get_item_group_levels(item_codes: list) -> dict:
	if not item_codes:
		return {}

	item = frappe.qb.DocType("Item")
	items = (
		frappe.qb.from_(item)
		.select(
			item.name,
			item.custom_item_group_l1,
			item.custom_item_group_l2,
			item.custom_item_group_l3,
		)
		.where(item.name.isin(item_codes))
		.run(as_dict=True)
	)
	return {d.name: d for d in items}


def get_columns(core_columns: list) -> list:
	"""Order: Item Code, Item Name, L1, L2, L3, Item Group, then the remaining core columns."""
	level_columns = [
		{
			"label": _("Item Group {0}").format(level.upper()),
			"fieldname": f"item_group_{level}",
			"fieldtype": "Link",
			"options": "Item Group",
			"width": 120,
		}
		for level in ITEM_GROUP_LEVELS
	]
	item_group = core_columns[ITEM_GROUP_INDEX]
	description = core_columns[DESCRIPTION_INDEX]
	return [
		*core_columns[:DESCRIPTION_INDEX],
		*level_columns,
		item_group,
		description,
		*core_columns[ITEM_GROUP_INDEX + 1 :],
	]


def get_row(core_row: list, levels: dict) -> list:
	level_values = [levels.get(f"custom_item_group_{level}") for level in ITEM_GROUP_LEVELS]
	return [
		*core_row[:DESCRIPTION_INDEX],
		*level_values,
		core_row[ITEM_GROUP_INDEX],
		core_row[DESCRIPTION_INDEX],
		*core_row[ITEM_GROUP_INDEX + 1 :],
	]
