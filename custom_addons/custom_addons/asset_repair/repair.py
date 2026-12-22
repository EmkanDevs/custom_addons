"""Asset Repair side of automatic Asset Repair from Material Issue.

These hooks run after the native ERPNext controller method, so the final cost is
always computed on the server after native recomputation, on save and on submit.
Manual repairs (custom_from_material_issue = 0) keep native behaviour: this
module only clears the automatic fields on them.
"""

import frappe
from frappe import _
from frappe.utils import flt, get_link_to_form

from custom_addons.custom_addons.asset_repair.common import (
	LINE_DOCTYPE,
	get_outgoing_values,
	get_purchase_invoice_amount,
)

TABLE_FIELD = "custom_material_issue_details"
PARTS_FIELD = "custom_total_spare_parts_cost"
SERVICE_FIELD = "custom_service_cost"
FLAG_FIELD = "custom_from_material_issue"
MATCH_FIELDS = ("company", "asset", "project")


# ---------------------------------------------------------------------------
# Hooks
# ---------------------------------------------------------------------------


def validate(doc, method=None):
	doc.set(FLAG_FIELD, 1 if is_managed(doc) else 0)
	if not doc.get(FLAG_FIELD):
		doc.set(TABLE_FIELD, [])
		doc.set(PARTS_FIELD, 0)
		doc.set(SERVICE_FIELD, 0)
		return

	validate_invariants(doc)
	lines = get_lines(doc)
	values = get_outgoing_values([line.stock_entry_detail for line in lines])
	sync_material_issue_rows(doc, lines, values)

	doc.set(PARTS_FIELD, flt(sum(values.values()), doc.precision(PARTS_FIELD)))
	doc.set(SERVICE_FIELD, get_service_cost(doc))
	# Repair Cost shows the full cost of the repair: issued spare parts plus service.
	doc.repair_cost = flt(doc.get(PARTS_FIELD) + doc.get(SERVICE_FIELD), doc.precision("repair_cost"))
	doc.total_repair_cost = doc.repair_cost


def after_insert(doc, method=None):
	"""Move the source rows of a cancelled automatic repair to its amendment."""
	for line in doc.flags.get("repair_amended_lines") or []:
		frappe.db.set_value(LINE_DOCTYPE, line.name, "asset_repair", doc.name)
	if doc.flags.get("repair_amended_lines"):
		doc.add_comment(
			"Info",
			_("Material Issues moved from cancelled Asset Repair {0}.").format(
				get_link_to_form("Asset Repair", doc.amended_from)
			),
		)


def on_trash(doc, method=None):
	if frappe.db.exists(LINE_DOCTYPE, {"asset_repair": doc.name}):
		frappe.throw(
			_(
				"Asset Repair {0} was created from Material Issues and keeps their history, so it cannot be deleted. Set its Repair Status to Cancelled instead."
			).format(doc.name),
			title=_("Cannot Delete"),
		)


def keep_asset_out_of_order(doc, method=None):
	"""Apply the native rule "a Pending repair means Out of Order" when an
	automatic repair is involved.

	Native AssetRepair.update_status resets the Asset status in two cases that
	break this rule: saving a Pending repair while the asset is already Out of
	Order, and completing or cancelling one repair while another for the same
	asset is still Pending.
	"""
	if not doc.asset:
		return
	pending = frappe.get_all(
		"Asset Repair",
		filters={"asset": doc.asset, "docstatus": ["<", 2], "repair_status": "Pending"},
		fields=["name", FLAG_FIELD],
	)
	if not any(repair.get(FLAG_FIELD) for repair in pending):
		return
	if frappe.db.get_value("Asset", doc.asset, "status") != "Out of Order":
		frappe.db.set_value("Asset", doc.asset, "status", "Out of Order")


# ---------------------------------------------------------------------------
# Provenance and protection
# ---------------------------------------------------------------------------


def is_managed(doc):
	"""Provenance comes only from the server: the service flag on insert, the
	stored value afterwards, or the cancelled automatic repair being amended.
	A value sent by a client is never trusted."""
	if not doc.is_new():
		return bool(frappe.db.get_value("Asset Repair", doc.name, FLAG_FIELD))
	if doc.flags.get("repair_service"):
		return True
	if doc.amended_from and frappe.db.get_value("Asset Repair", doc.amended_from, FLAG_FIELD):
		doc.flags.repair_amended_lines = frappe.get_all(
			LINE_DOCTYPE,
			filters={"asset_repair": doc.amended_from, "status": "Active"},
			fields=["name", "stock_entry", "stock_entry_detail", "posting_datetime"],
		)
		return True
	return False


def validate_invariants(doc):
	if doc.get("stock_consumption") or doc.get("capitalize_repair_cost") or doc.get("stock_items"):
		frappe.throw(
			_(
				"This Asset Repair was created from Material Issues. The parts were already issued from the warehouse, so Stock Consumption and Capitalize Repair Cost cannot be used."
			),
			title=_("Not Allowed"),
		)

	original = get_original(doc)
	if not original:
		return
	for field in MATCH_FIELDS:
		if (doc.get(field) or None) != (original.get(field) or None):
			frappe.throw(
				_("{0} cannot be changed on an Asset Repair created from Material Issues.").format(
					_(doc.meta.get_label(field))
				),
				title=_("Not Allowed"),
			)


def get_original(doc):
	if not doc.is_new():
		return frappe.db.get_value("Asset Repair", doc.name, MATCH_FIELDS, as_dict=True)
	if doc.amended_from:
		return frappe.db.get_value("Asset Repair", doc.amended_from, MATCH_FIELDS, as_dict=True)
	return None


# ---------------------------------------------------------------------------
# Links and costs
# ---------------------------------------------------------------------------


def get_lines(doc):
	if doc.is_new():
		return doc.flags.get("repair_pending_lines") or doc.flags.get("repair_amended_lines") or []
	return frappe.get_all(
		LINE_DOCTYPE,
		filters={"asset_repair": doc.name, "status": "Active"},
		fields=["stock_entry", "stock_entry_detail", "posting_datetime"],
	)


def sync_material_issue_rows(doc, lines, values):
	"""One row per source Stock Entry, in posting order, rebuilt from persisted lines.
	Each row shows the spare parts cost of its own Stock Entry for this repair.

	Existing row objects are kept so the database unique key (parent, stock_entry)
	is never hit by a delete-and-insert of the same link.
	"""
	cost_by_entry = {}
	for line in sorted(lines, key=lambda line: (line.posting_datetime, line.stock_entry)):
		cost_by_entry[line.stock_entry] = cost_by_entry.get(line.stock_entry, 0) + flt(
			values.get(line.stock_entry_detail)
		)

	existing = {row.stock_entry: row for row in doc.get(TABLE_FIELD) or []}
	rows = [existing.get(stock_entry) or {"stock_entry": stock_entry} for stock_entry in cost_by_entry]
	doc.set(TABLE_FIELD, [])
	for idx, row in enumerate(rows, start=1):
		child = doc.append(TABLE_FIELD, row)
		child.idx = idx
		child.spare_parts_cost = flt(cost_by_entry[child.stock_entry], child.precision("spare_parts_cost"))


def get_service_cost(doc):
	"""The service expense booked on one eligible Purchase Invoice."""
	if not doc.purchase_invoice:
		return 0

	invoice = frappe.db.get_value(
		"Purchase Invoice", doc.purchase_invoice, ["company", "docstatus"], as_dict=True
	)
	link = get_link_to_form("Purchase Invoice", doc.purchase_invoice)
	if not invoice or invoice.docstatus != 1:
		frappe.throw(_("Purchase Invoice {0} must be submitted.").format(link), title=_("Invalid Invoice"))
	if invoice.company != doc.company:
		frappe.throw(
			_("Purchase Invoice {0} belongs to another company.").format(link), title=_("Invalid Invoice")
		)

	used_by = frappe.get_all(
		"Asset Repair",
		filters={
			"purchase_invoice": doc.purchase_invoice,
			"name": ["!=", doc.name],
			"docstatus": ["<", 2],
		},
		pluck="name",
	)
	if used_by:
		frappe.throw(
			_(
				"Purchase Invoice {0} is already linked to Asset Repair {1}. One invoice cannot be counted on two repairs."
			).format(link, ", ".join(used_by)),
			title=_("Invoice Already Used"),
		)

	other_assets = set()
	if frappe.db.has_column("Purchase Invoice Item", "asset"):
		other_assets = {
			asset
			for asset in frappe.get_all(
				"Purchase Invoice Item",
				filters={"parent": doc.purchase_invoice, "asset": ["is", "set"]},
				pluck="asset",
			)
			if asset != doc.asset
		}
	if other_assets:
		frappe.throw(
			_(
				"Purchase Invoice {0} has lines for other assets ({1}). Its full amount cannot be counted on this repair. Leave the invoice empty here."
			).format(link, ", ".join(sorted(other_assets))),
			title=_("Invoice Covers Other Assets"),
		)

	return flt(get_purchase_invoice_amount(doc.purchase_invoice), doc.precision(SERVICE_FIELD))


@frappe.whitelist()
def get_repair_cost_for_purchase_invoice(purchase_invoice: str) -> float:
	"""Replaces the native method the Asset Repair form calls when a Purchase Invoice
	is picked. Native counts only non-stock lines; here the invoice Net Total counts."""
	if not purchase_invoice:
		return 0.0
	frappe.has_permission("Purchase Invoice", "read", purchase_invoice, throw=True)
	return get_purchase_invoice_amount(purchase_invoice)
