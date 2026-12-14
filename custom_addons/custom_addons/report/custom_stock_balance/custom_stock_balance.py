# Copyright (c) 2026, Custom Addons and contributors
# License: GNU General Public License v3. See license.txt

import frappe

from erpnext.stock.report.stock_balance.stock_balance import StockBalanceReport


def execute(filters=None):
	return CustomStockBalanceReport(filters).run()


class CustomStockBalanceReport(StockBalanceReport):
	"""Standard Stock Balance report with an extra "Active Items Only" filter."""

	def prepare_opening_data_from_closing_balance(self) -> None:
		super().prepare_opening_data_from_closing_balance()

		if not self.filters.get("active_items_only") or not self.opening_data:
			return

		item_codes = {key[1] for key in self.opening_data}
		disabled_items = set(
			frappe.get_all(
				"Item", filters={"name": ("in", list(item_codes)), "disabled": 1}, pluck="name"
			)
		)

		for key in [key for key in self.opening_data if key[1] in disabled_items]:
			del self.opening_data[key]

	def apply_items_filters(self, query, item_table) -> str:
		query = super().apply_items_filters(query, item_table)

		if self.filters.get("active_items_only"):
			query = query.where(item_table.disabled == 0)

		return query
