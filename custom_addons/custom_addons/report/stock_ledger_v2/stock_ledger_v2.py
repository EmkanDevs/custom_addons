# # Copyright (c) 2025, Finbyz and contributors
# # For license information, please see license.txt

# Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors
# License: GNU General Public License v3. See license.txt


from operator import itemgetter
from typing import Any, TypedDict

import frappe
from frappe import _
from frappe.query_builder import Order
from frappe.query_builder.functions import Coalesce
from frappe.utils import add_days, cint, date_diff, flt, getdate
from frappe.utils.nestedset import get_descendants_of

import erpnext
from erpnext.stock.doctype.inventory_dimension.inventory_dimension import get_inventory_dimensions
from erpnext.stock.doctype.warehouse.warehouse import apply_warehouse_filter
from erpnext.stock.report.stock_ageing.stock_ageing import FIFOSlots, get_average_age
from erpnext.stock.utils import add_additional_uom_columns


class StockBalanceFilter(TypedDict):
	company: str | None
	from_date: str
	to_date: str
	item_group: str | None
	item: str | None
	warehouse: str | None
	warehouse_type: str | None
	include_uom: str | None  # include extra info in converted UOM
	show_stock_ageing_data: bool
	show_variant_attributes: bool


SLEntry = dict[str, Any]


def execute(filters: StockBalanceFilter | None = None):
	return StockBalanceReport(filters).run()


class StockBalanceReport:
	def __init__(self, filters: StockBalanceFilter | None) -> None:
		self.filters = filters
		self.from_date = getdate(filters.get("from_date"))
		self.to_date = getdate(filters.get("to_date"))

		self.start_from = None
		self.data = []
		self.columns = []
		self.sle_entries: list[SLEntry] = []
		self.set_company_currency()

	def set_company_currency(self) -> None:
		if self.filters.get("company"):
			self.company_currency = erpnext.get_company_currency(self.filters.get("company"))
		else:
			self.company_currency = frappe.db.get_single_value("Global Defaults", "default_currency")

	def run(self):
		self.float_precision = cint(frappe.db.get_default("float_precision")) or 3

		self.inventory_dimensions = self.get_inventory_dimension_fields()
		self.prepare_opening_data_from_closing_balance()
		self.prepare_stock_ledger_entries()
		self.prepare_new_data()

		if not self.columns:
			self.columns = self.get_columns()

		self.add_additional_uom_columns()

		return self.columns, self.data

	def prepare_opening_data_from_closing_balance(self) -> None:
		self.opening_data = frappe._dict({})

		closing_balance = self.get_closing_balance()
		if not closing_balance:
			return

		self.start_from = add_days(closing_balance[0].to_date, 1)
		res = frappe.get_doc("Closing Stock Balance", closing_balance[0].name).get_prepared_data()

		for entry in res.data:
			entry = frappe._dict(entry)

			group_by_key = self.get_group_by_key(entry)
			if group_by_key not in self.opening_data:
				self.opening_data.setdefault(group_by_key, entry)

	def prepare_new_data(self):
		self.item_warehouse_map = self.get_item_warehouse_map()

		if self.filters.get("show_stock_ageing_data"):
			self.filters["show_warehouse_wise_stock"] = True
			item_wise_fifo_queue = FIFOSlots(self.filters, self.sle_entries).generate()

		_func = itemgetter(1)

		del self.sle_entries

		sre_details = self.get_sre_reserved_qty_details()

		variant_values = {}
		if self.filters.get("show_variant_attributes"):
			variant_values = self.get_variant_values_for()

		for _key, report_data in self.item_warehouse_map.items():
			if variant_data := variant_values.get(report_data.item_code):
				report_data.update(variant_data)

			if self.filters.get("show_stock_ageing_data"):
				opening_fifo_queue = self.get_opening_fifo_queue(report_data) or []

				fifo_queue = []
				if fifo_queue := item_wise_fifo_queue.get((report_data.item_code, report_data.warehouse)):
					fifo_queue = fifo_queue.get("fifo_queue")

				if fifo_queue:
					opening_fifo_queue.extend(fifo_queue)

				stock_ageing_data = {"average_age": 0, "earliest_age": 0, "latest_age": 0}
				if opening_fifo_queue:
					fifo_queue = sorted(filter(_func, opening_fifo_queue), key=_func)
					if not fifo_queue:
						continue

					to_date = self.to_date
					stock_ageing_data["average_age"] = get_average_age(fifo_queue, to_date)
					stock_ageing_data["earliest_age"] = date_diff(to_date, fifo_queue[0][1])
					stock_ageing_data["latest_age"] = date_diff(to_date, fifo_queue[-1][1])
					stock_ageing_data["fifo_queue"] = fifo_queue

				report_data.update(stock_ageing_data)

			report_data.update(
				{"reserved_stock": sre_details.get((report_data.item_code, report_data.warehouse), 0.0)}
			)

			if (
				not self.filters.get("include_zero_stock_items")
				and report_data
				and report_data.bal_qty == 0
				and report_data.bal_val == 0
			):
				continue

			self.data.append(report_data)

	def get_item_warehouse_map(self):
		item_warehouse_map = {}
		self.opening_vouchers = self.get_opening_vouchers()

		if self.filters.get("show_stock_ageing_data"):
			self.sle_entries = self.sle_query.run(as_dict=True)

		# HACK: This is required to avoid causing db query in flt
		_system_settings = frappe.get_cached_doc("System Settings")
		with frappe.db.unbuffered_cursor():
			if not self.filters.get("show_stock_ageing_data"):
				self.sle_entries = self.sle_query.run(as_dict=True, as_iterator=True)

			for entry in self.sle_entries:
				group_by_key = self.get_group_by_key(entry)
				if group_by_key not in item_warehouse_map:
					self.initialize_data(item_warehouse_map, group_by_key, entry)

				self.prepare_item_warehouse_map(item_warehouse_map, entry, group_by_key)

				if self.opening_data.get(group_by_key):
					del self.opening_data[group_by_key]

		for group_by_key, entry in self.opening_data.items():
			if group_by_key not in item_warehouse_map:
				self.initialize_data(item_warehouse_map, group_by_key, entry)

		item_warehouse_map = filter_items_with_no_transactions(
			item_warehouse_map, self.float_precision, self.inventory_dimensions
		)

		return item_warehouse_map

	def get_sre_reserved_qty_details(self) -> dict:
		from erpnext.stock.doctype.stock_reservation_entry.stock_reservation_entry import (
			get_sre_reserved_qty_for_items_and_warehouses as get_reserved_qty_details,
		)

		item_code_list, warehouse_list = [], []
		for d in self.item_warehouse_map:
			item_code_list.append(d[1])
			warehouse_list.append(d[2])

		return get_reserved_qty_details(item_code_list, warehouse_list)

	def prepare_item_warehouse_map(self, item_warehouse_map, entry, group_by_key):
		qty_dict = item_warehouse_map[group_by_key]
		for field in self.inventory_dimensions:
			qty_dict[field] = entry.get(field)

		if entry.voucher_type == "Stock Reconciliation" and (not entry.batch_no or entry.serial_no):
			qty_diff = flt(entry.qty_after_transaction) - flt(qty_dict.bal_qty)
		else:
			qty_diff = flt(entry.actual_qty)

		value_diff = flt(entry.stock_value_difference)

		if entry.posting_date < self.from_date or entry.voucher_no in self.opening_vouchers.get(
			entry.voucher_type, []
		):
			qty_dict.opening_qty += qty_diff
			qty_dict.opening_val += value_diff

		elif entry.posting_date >= self.from_date and entry.posting_date <= self.to_date:
			# Update the transaction type specific quantities
			if entry.stock_entry_type == "Material Transfer":
				if qty_diff > 0:
					qty_dict.transfer_in_qty += qty_diff
				else:
					qty_dict.transfer_out_qty += abs(qty_diff)
					if abs(qty_diff) > 0:
						current_val_rate = entry.valuation_rate if entry.valuation_rate else qty_dict.val_rate
						qty_dict.transfer_out_val += abs(qty_diff) * flt(current_val_rate)
			elif entry.stock_entry_type == "Material Issue":
				if qty_diff < 0:
					qty_dict.issued_qty += abs(qty_diff)
					qty_dict.issued_val += abs(value_diff)
			elif entry.stock_entry_type == "Material Receipt":
				if qty_diff > 0:
					qty_dict.return_qty += qty_diff

			
			# Handle Purchase Receipt with petty cash check
			elif entry.voucher_type == "Purchase Receipt":
				qty_dict.purchased_qty += flt(qty_diff) if flt(qty_diff) > 0 else 0
				if entry.get("is_petty_cash"):  # Now available from the join
					qty_dict.petty_cash_qty += qty_diff if qty_diff > 0 else 0
			
			elif entry.voucher_type == "Purchase Invoice":
				qty_dict.purchased_qty += flt(qty_diff) if qty_diff > 0 else 0

			# Standard in/out quantity tracking
			if flt(qty_diff, self.float_precision) >= 0:
				qty_dict.in_qty += qty_diff
			else:
				qty_dict.out_qty += abs(qty_diff)

			if flt(value_diff, self.float_precision) >= 0:
				qty_dict.in_val += value_diff
			else:
				qty_dict.out_val += abs(value_diff)

		qty_dict.val_rate = entry.valuation_rate
		qty_dict.bal_qty += qty_diff
		qty_dict.bal_val += value_diff
  		
	def initialize_data(self, item_warehouse_map, group_by_key, entry):
		opening_data = self.opening_data.get(group_by_key, {})

		item_warehouse_map[group_by_key] = frappe._dict(
			{
				"item_code": entry.item_code,
				"warehouse": entry.warehouse,
				"item_group": entry.item_group,
				"item_group_l1": entry.item_group_l1,
				"item_group_l2": entry.item_group_l2,
				"item_group_l3": entry.item_group_l3,
				"company": entry.company,
				"currency": self.company_currency,
				"stock_uom": entry.stock_uom,
				"item_name": entry.item_name,
				"expense_account": entry.get("expense_account"),
				"opening_qty": opening_data.get("bal_qty") or 0.0,
				"opening_val": opening_data.get("bal_val") or 0.0,
				
				# Transaction type specific quantities
				"purchased_qty": 0.0,
				"petty_cash_qty": 0.0,
				"transfer_in_qty": 0.0,
				"return_qty": 0.0,
				"issued_qty": 0.0,
				"issued_val": 0.0,
				"transfer_out_qty": 0.0,
				"transfer_out_val": 0.0,

				"opening_fifo_queue": opening_data.get("fifo_queue") or [],
				"in_qty": 0.0,
				"in_val": 0.0,
				"out_qty": 0.0,
				"out_val": 0.0,
				"bal_qty": opening_data.get("bal_qty") or 0.0,
				"bal_val": opening_data.get("bal_val") or 0.0,
				"val_rate": 0.0,
			}
		)

	def get_group_by_key(self, row) -> tuple:
		group_by_key = [row.company, row.item_code, row.warehouse]

		for fieldname in self.inventory_dimensions:
			if not row.get(fieldname):
				continue

			if self.filters.get(fieldname) or self.filters.get("show_dimension_wise_stock"):
				group_by_key.append(row.get(fieldname))

		return tuple(group_by_key)

	def get_closing_balance(self) -> list[dict[str, Any]]:
		if self.filters.get("ignore_closing_balance"):
			return []

		table = frappe.qb.DocType("Closing Stock Balance")

		query = (
			frappe.qb.from_(table)
			.select(table.name, table.to_date)
			.where(
				(table.docstatus == 1)
				& (table.company == self.filters.company)
				& (table.to_date <= self.from_date)
				& (table.status == "Completed")
			)
			.orderby(table.to_date, order=Order.desc)
			.limit(1)
		)

		for fieldname in ["warehouse", "item_code", "item_group", "warehouse_type"]:
			if self.filters.get(fieldname):
				query = query.where(table[fieldname] == self.filters.get(fieldname))

		return query.run(as_dict=True)

	def prepare_stock_ledger_entries(self):
		sle = frappe.qb.DocType("Stock Ledger Entry")
		item_table = frappe.qb.DocType("Item")
		stock_entry = frappe.qb.DocType("Stock Entry")
		stock_entry_detail = frappe.qb.DocType("Stock Entry Detail")
		purchase_receipt = frappe.qb.DocType("Purchase Receipt")

		query = (
			frappe.qb.from_(sle)
			.inner_join(item_table)
			.on(sle.item_code == item_table.name)
			.left_join(stock_entry)
			.on(
				(sle.voucher_type == "Stock Entry")
				& (sle.voucher_no == stock_entry.name)
			)
			.left_join(stock_entry_detail).on(
				(sle.voucher_type == "Stock Entry")
				& (sle.voucher_detail_no == stock_entry_detail.name)
			)
			.left_join(purchase_receipt)
			.on(
				(sle.voucher_type == "Purchase Receipt")
				& (sle.voucher_no == purchase_receipt.name)
			)
			.select(
				sle.item_code,
				sle.warehouse,
				sle.posting_date,
				sle.actual_qty,
				sle.valuation_rate,
				sle.company,
				sle.voucher_type,
				sle.qty_after_transaction,
				sle.stock_value_difference,
				sle.item_code.as_("name"),
				sle.voucher_no,
				sle.stock_value,
				sle.batch_no,
				sle.serial_no,
				sle.serial_and_batch_bundle,
				sle.has_serial_no,
				item_table.item_group,
				item_table.custom_item_group_l1.as_("item_group_l1"),
				item_table.custom_item_group_l2.as_("item_group_l2"),
				item_table.custom_item_group_l3.as_("item_group_l3"),
				item_table.stock_uom,
				item_table.item_name,
				stock_entry.stock_entry_type,
				stock_entry_detail.expense_account,
				purchase_receipt.is_petty_cash,
			)
			.where(
				(sle.docstatus < 2)
				& (sle.is_cancelled == 0)
			)
			.orderby(sle.posting_datetime)
			.orderby(sle.creation)
		)

		# ✅ ACTIVE ITEMS FILTER
		# Checkbox: active_items (default = 1)
		if self.filters.get("active_items"):
			query = query.where(item_table.disabled == 0)

		# Existing filters (UNCHANGED)
		query = self.apply_inventory_dimensions_filters(query, sle)
		query = self.apply_warehouse_filters(query, sle)
		query = self.apply_items_filters(query, item_table)
		query = self.apply_date_filters(query, sle)

		if self.filters.get("company"):
			query = query.where(sle.company == self.filters.get("company"))

		self.sle_query = query


	def apply_inventory_dimensions_filters(self, query, sle) -> str:
		inventory_dimension_fields = self.get_inventory_dimension_fields()
		if inventory_dimension_fields:
			for fieldname in inventory_dimension_fields:
				query = query.select(fieldname)
				if self.filters.get(fieldname):
					query = query.where(sle[fieldname].isin(self.filters.get(fieldname)))

		return query

	def apply_warehouse_filters(self, query, sle) -> str:
		warehouse_table = frappe.qb.DocType("Warehouse")

		if self.filters.get("warehouse"):
			query = apply_warehouse_filter(query, sle, self.filters)
		elif warehouse_type := self.filters.get("warehouse_type"):
			query = (
				query.join(warehouse_table)
				.on(warehouse_table.name == sle.warehouse)
				.where(warehouse_table.warehouse_type == warehouse_type)
			)

		return query

	def apply_items_filters(self, query, item_table) -> str:
		if item_group := self.filters.get("item_group"):
			children = get_descendants_of("Item Group", item_group, ignore_permissions=True)
			query = query.where(item_table.item_group.isin([*children, item_group]))

		for field in ["item_code", "brand"]:
			if not self.filters.get(field):
				continue
			elif field == "item_code":
				query = query.where(item_table.name == self.filters.get(field))
			else:
				query = query.where(item_table[field] == self.filters.get(field))

		return query

	def apply_date_filters(self, query, sle) -> str:
		if not self.filters.ignore_closing_balance and self.start_from:
			query = query.where(sle.posting_date >= self.start_from)

		if self.to_date:
			query = query.where(sle.posting_date <= self.to_date)

		return query

	def get_columns(self):
		columns = [
			{
				"label": _("Item Code"),
				"fieldname": "item_code",
				"fieldtype": "Link",
				"options": "Item",
				"width": 120,
			},
			{
				"label": _("Item Name / Description"),
				"fieldname": "item_name",
				"width": 180,
			},
			{
				"label": _("Item Group L1"),
				"fieldname": "item_group_l1",
				"fieldtype": "Link",
				"options": "Item Group",
				"width": 120,
			},
			{
				"label": _("Item Group L2"),
				"fieldname": "item_group_l2",
				"fieldtype": "Link",
				"options": "Item Group",
				"width": 120,
			},
			{
				"label": _("Item Group L3"),
				"fieldname": "item_group_l3",
				"fieldtype": "Link",
				"options": "Item Group",
				"width": 120,
			},
			{
				"label": _("Item Group (Category)"),
				"fieldname": "item_group",
				"fieldtype": "Link",
				"options": "Item Group",
				"width": 130,
			},
			{
				"label": _("Expense Account"),
				"fieldname": "expense_account",
				"fieldtype": "Link",
				"options": "Account",
				"width": 150,
			},
			{
				"label": _("Warehouse (Stock Location)"),
				"fieldname": "warehouse",
				"fieldtype": "Link",
				"options": "Warehouse",
				"width": 140,
			},
		]

		for dimension in get_inventory_dimensions():
			columns.append(
				{
					"label": _(f"{dimension.doctype} (Inventory Dimension)"),
					"fieldname": dimension.fieldname,
					"fieldtype": "Link",
					"options": dimension.doctype,
					"width": 120,
				}
			)

		columns.extend(
			[
				{
					"label": _("Stock UOM (Unit of Measure)"),
					"fieldname": "stock_uom",
					"fieldtype": "Link",
					"options": "UOM",
					"width": 120,
				},
				{
					"label": _("Balance Quantity (Current Stock)"),
					"fieldname": "bal_qty",
					"fieldtype": "Float",
					"width": 160,
					"convertible": "qty",
				},
				{
					"label": _("Balance Value (Current Stock Worth)"),
					"fieldname": "bal_val",
					"fieldtype": "Currency",
					"width": 160,
					"options": "Company:company:default_currency",
				},
				{
					"label": _("Opening Quantity (Start of Period)"),
					"fieldname": "opening_qty",
					"fieldtype": "Float",
					"width": 160,
					"convertible": "qty",
				},
				{
					"label": _("Opening Value (Start Stock Worth)"),
					"fieldname": "opening_val",
					"fieldtype": "Currency",
					"width": 160,
					"options": "Company:company:default_currency",
				},

				# --- Transactional Columns ---
				{
					"label": _("Purchased Qty (From Purchase Orders)"),
					"fieldname": "purchased_qty",
					"fieldtype": "Float",
					"width": 180,
					"convertible": "qty",
				},
				{
					"label": _("Petty Cash Qty (Manual Purchases)"),
					"fieldname": "petty_cash_qty",
					"fieldtype": "Float",
					"width": 180,
					"convertible": "qty",
				},
				{
					"label": _("Transfer In Qty (Received from Another Warehouse)"),
					"fieldname": "transfer_in_qty",
					"fieldtype": "Float",
					"width": 220,
					"convertible": "qty",
				},
				{
					"label": _("Return Qty (Customer or Production Returns)"),
					"fieldname": "return_qty",
					"fieldtype": "Float",
					"width": 200,
					"convertible": "qty",
				},
				{
					"label": _("Issued Qty (Used or Sold)"),
					"fieldname": "issued_qty",
					"fieldtype": "Float",
					"width": 150,
					"convertible": "qty",
				},
				{
					"label": _("Issued Amount (Used or Sold)"),
					"fieldname": "issued_val",
					"fieldtype": "Currency",
					"width": 180,
					"options": "Company:company:default_currency",
				},
				{
					"label": _("Transfer Out Qty (Sent to Another Warehouse)"),
					"fieldname": "transfer_out_qty",
					"fieldtype": "Float",
					"width": 220,
					"convertible": "qty",
				},

				# --- Standard Movement Columns ---
				{
					"label": _("Total In Qty (All Incoming Stock)"),
					"fieldname": "in_qty",
					"fieldtype": "Float",
					"width": 160,
					"convertible": "qty",
				},
				{
					"label": _("Total In Value (Value of Stock Received)"),
					"fieldname": "in_val",
					"fieldtype": "Float",
					"width": 180,
				},
				{
					"label": _("Total Out Qty (All Outgoing Stock)"),
					"fieldname": "out_qty",
					"fieldtype": "Float",
					"width": 160,
					"convertible": "qty",
				},
				{
					"label": _("Total Out Value (Value of Stock Issued)"),
					"fieldname": "out_val",
					"fieldtype": "Float",
					"width": 180,
				},
				{
					"label": _("Valuation Rate (Per Unit Value)"),
					"fieldname": "val_rate",
					"fieldtype": self.filters.valuation_field_type or "Currency",
					"width": 150,
					"convertible": "rate",
					"options": "Company:company:default_currency"
					if self.filters.valuation_field_type == "Currency"
					else None,
				},
				{
					"label": _("Transfer Out Value"),
					"fieldname": "transfer_out_val",
					"fieldtype": "Float",
					"width": 180,
				},
				{
					"label": _("Reserved Stock (Allocated for Orders)"),
					"fieldname": "reserved_stock",
					"fieldtype": "Float",
					"width": 180,
					"convertible": "qty",
				},
				{
					"label": _("Company Name"),
					"fieldname": "company",
					"fieldtype": "Link",
					"options": "Company",
					"width": 150,
				},
			]
		)

		if self.filters.get("show_stock_ageing_data"):
			columns += [
				{
					"label": _("Average Age (Days in Stock)"),
					"fieldname": "average_age",
					"width": 160,
				},
				{
					"label": _("Oldest Stock Age (Earliest Received)"),
					"fieldname": "earliest_age",
					"width": 180,
				},
				{
					"label": _("Newest Stock Age (Most Recent Entry)"),
					"fieldname": "latest_age",
					"width": 180,
				},
			]

		if self.filters.get("show_variant_attributes"):
			columns += [
				{
					"label": _(f"{att_name} (Variant Attribute)"),
					"fieldname": att_name,
					"width": 140,
				}
				for att_name in get_variants_attributes()
			]

		return columns


	def add_additional_uom_columns(self):
		if not self.filters.get("include_uom"):
			return

		conversion_factors = self.get_itemwise_conversion_factor()
		add_additional_uom_columns(self.columns, self.data, self.filters.include_uom, conversion_factors)

	def get_itemwise_conversion_factor(self):
		items = []
		if self.filters.item_code or self.filters.item_group:
			items = [d.item_code for d in self.data]

		table = frappe.qb.DocType("UOM Conversion Detail")
		query = (
			frappe.qb.from_(table)
			.select(
				table.conversion_factor,
				table.parent,
			)
			.where((table.parenttype == "Item") & (table.uom == self.filters.include_uom))
		)

		if items:
			query = query.where(table.parent.isin(items))

		result = query.run(as_dict=1)
		if not result:
			return {}

		return {d.parent: d.conversion_factor for d in result}

	def get_variant_values_for(self):
		"""Returns variant values for items."""
		attribute_map = {}
		items = []
		if self.filters.item_code or self.filters.item_group:
			items = [d.item_code for d in self.data]

		filters = {}
		if items:
			filters = {"parent": ("in", items)}

		attribute_info = frappe.get_all(
			"Item Variant Attribute",
			fields=["parent", "attribute", "attribute_value"],
			filters=filters,
		)

		for attr in attribute_info:
			attribute_map.setdefault(attr["parent"], {})
			attribute_map[attr["parent"]].update({attr["attribute"]: attr["attribute_value"]})

		return attribute_map

	def get_opening_vouchers(self):
		opening_vouchers = {"Stock Entry": [], "Stock Reconciliation": []}

		se = frappe.qb.DocType("Stock Entry")
		sr = frappe.qb.DocType("Stock Reconciliation")

		vouchers_data = (
			frappe.qb.from_(
				(
					frappe.qb.from_(se)
					.select(se.name, Coalesce("Stock Entry").as_("voucher_type"))
					.where((se.docstatus == 1) & (se.posting_date <= self.to_date) & (se.is_opening == "Yes"))
				)
				+ (
					frappe.qb.from_(sr)
					.select(sr.name, Coalesce("Stock Reconciliation").as_("voucher_type"))
					.where(
						(sr.docstatus == 1)
						& (sr.posting_date <= self.to_date)
						& (sr.purpose == "Opening Stock")
					)
				)
			).select("voucher_type", "name")
		).run(as_dict=True)

		if vouchers_data:
			for d in vouchers_data:
				opening_vouchers[d.voucher_type].append(d.name)

		return opening_vouchers

	@staticmethod
	def get_inventory_dimension_fields():
		return [dimension.fieldname for dimension in get_inventory_dimensions()]

	@staticmethod
	def get_opening_fifo_queue(report_data):
		opening_fifo_queue = report_data.get("opening_fifo_queue") or []
		for row in opening_fifo_queue:
			row[1] = getdate(row[1])

		return opening_fifo_queue


def filter_items_with_no_transactions(
	iwb_map, float_precision: float, inventory_dimensions: list | None = None
):
	pop_keys = []
	for group_by_key in iwb_map:
		qty_dict = iwb_map[group_by_key]

		no_transactions = True
		for key, val in qty_dict.items():
			if inventory_dimensions and key in inventory_dimensions:
				continue

			if key in [
				"item_code",
				"warehouse",
				"item_name",
				"expense_account",
				"item_group",
				"item_group_l1",
				"item_group_l2",
				"item_group_l3",
				"project",
				"stock_uom",
				"company",
				"opening_fifo_queue",
			]:
				continue

			val = flt(val, float_precision)
			qty_dict[key] = val
			if key != "val_rate" and val:
				no_transactions = False

		if no_transactions:
			pop_keys.append(group_by_key)

	for key in pop_keys:
		iwb_map.pop(key)

	return iwb_map


def get_variants_attributes() -> list[str]:
	"""Return all item variant attributes."""
	return frappe.get_all("Item Attribute", pluck="name")