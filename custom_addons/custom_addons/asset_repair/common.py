import frappe
from frappe.query_builder.functions import Sum
from frappe.utils import flt

LINE_DOCTYPE = "Repair Issue Line"


def get_outgoing_values(details):
	"""Posted outgoing stock value per Stock Entry Detail, in company currency.

	Read from the live (non-cancelled) Stock Ledger, so a valuation repost is
	picked up on the next save. A row with no ledger entry is absent from the result.
	"""
	if not details:
		return {}

	sle = frappe.qb.DocType("Stock Ledger Entry")
	rows = (
		frappe.qb.from_(sle)
		.select(sle.voucher_detail_no, Sum(sle.stock_value_difference).as_("value"))
		.where(
			(sle.voucher_type == "Stock Entry")
			& (sle.voucher_detail_no.isin(list(details)))
			& (sle.is_cancelled == 0)
		)
		.groupby(sle.voucher_detail_no)
	).run(as_dict=True)
	return {row.voucher_detail_no: -flt(row.value) for row in rows}


def has_work_evidence(repair):
	"""True when the workshop has recorded work that must not be silently retired.

	A repair the workshop already set to Cancelled has been reviewed, so it never counts.
	The Description written by the service is not work: only a changed one counts.
	"""
	if repair.get("repair_status") == "Cancelled":
		return False
	return bool(
		repair.get("purchase_invoice")
		or is_edited_description(repair)
		or repair.get("actions_performed")
		or repair.get("completion_date")
		or repair.get("repair_status") == "Completed"
	)


def get_active_lines(repair_name):
	return frappe.get_all(
		LINE_DOCTYPE,
		filters={"asset_repair": repair_name, "status": "Active"},
		fields=["stock_entry", "posting_datetime", "item_code", "stock_qty", "stock_uom"],
	)


def build_description(lines):
	"""The Description the service writes: one line per Material Issue with its items.

	Built only from the lines, in a fixed order, so the same lines always give the same text.
	"""
	by_entry = {}
	for line in sorted(lines, key=lambda line: (line.posting_datetime, line.stock_entry)):
		by_entry.setdefault(line.stock_entry, []).append(line)
	if not by_entry:
		return ""

	# Not translated: the text must not change with the user's language.
	text = ["Spare parts issued by Material Issue:"]
	for stock_entry, entry_lines in by_entry.items():
		items = ", ".join(
			f"{line.item_code} ({flt(line.stock_qty):g} {line.stock_uom})"
			for line in sorted(entry_lines, key=lambda line: (line.item_code, flt(line.stock_qty)))
		)
		text.append(f"- {stock_entry}: {items}")
	return "\n".join(text)


def is_edited_description(repair):
	description = (repair.get("description") or "").strip()
	if not description:
		return False
	return description != build_description(get_active_lines(repair.get("name")))


def get_purchase_invoice_amount(purchase_invoice):
	"""The Net Total of the invoice in company currency, before taxes.

	Fixed-asset lines are left out: they are new assets, not repair cost.
	"""
	amounts = frappe.get_all(
		"Purchase Invoice Item",
		filters={"parent": purchase_invoice, "parenttype": "Purchase Invoice", "is_fixed_asset": 0},
		pluck="base_net_amount",
	)
	return flt(sum(flt(amount) for amount in amounts))
