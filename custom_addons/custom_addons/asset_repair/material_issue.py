"""Stock Entry side of automatic Asset Repair.

A submitted Material Issue row that carries an Asset (on the row, or on the header
as a fallback) is attributed to a draft Asset Repair for that company, asset and
project. Rows without an Asset are ignored, so an issue without any Asset is
submitted exactly as before.

All work runs inside the Stock Entry transaction. Any failure rolls back the
whole submission, so a repair is never silently lost. This module never posts
stock or GL entries: the Material Issue stays the only stock movement.
"""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cstr, escape_html, get_datetime, get_link_to_form, now_datetime

from custom_addons.custom_addons.asset_repair.common import (
	LINE_DOCTYPE,
	build_description,
	get_active_lines,
	get_outgoing_values,
	has_work_evidence,
)

REPAIRABLE_BLOCKED_STATUSES = ("Sold", "Scrapped", "Cancelled", "Draft", "Fully Depreciated")
COMMON_DIMENSIONS = ("cost_center", "department", "region_location", "employee", "task")


# ---------------------------------------------------------------------------
# Hooks
# ---------------------------------------------------------------------------


def on_submit(doc, method=None):
	if doc.purpose == "Material Receipt":
		flag_return_for_review(doc)
		return

	if qualifies(doc):
		show_repairs(attribute_issue(doc))


def attribute_issue(doc):
	"""Attach every asset row of a submitted Material Issue to its Asset Repair.
	Returns the Asset Repairs touched."""
	rows = get_asset_rows(doc)
	if not rows:
		return []

	validate_assets(doc, rows)
	lock_assets(sorted({row.asset for row in rows}))
	rows = drop_already_attributed(rows)

	groups = defaultdict(list)
	for row in rows:
		groups[(row.asset, row.project)].append(row)

	return [
		attach_rows(doc, asset, project, groups[(asset, project)]).name for asset, project in sorted(groups)
	]


def before_cancel(doc, method=None):
	for repair in get_active_lines_by_repair(doc.name):
		state = frappe.db.get_value(
			"Asset Repair",
			repair,
			[
				"name",
				"docstatus",
				"purchase_invoice",
				"description",
				"actions_performed",
				"completion_date",
				"repair_status",
			],
			as_dict=True,
		)
		if state.docstatus == 1:
			frappe.throw(
				_(
					"Stock Entry {0} is included in submitted Asset Repair {1}. Cancel and amend the Asset Repair first, then cancel this Stock Entry."
				).format(doc.name, get_link_to_form("Asset Repair", repair)),
				title=_("Linked Asset Repair"),
			)
		if state.docstatus == 0 and not has_other_sources(repair, doc.name) and has_work_evidence(state):
			frappe.throw(
				_(
					"Stock Entry {0} is the only Material Issue on Asset Repair {1}, which already has work details or a Purchase Invoice. Review the Asset Repair first: clear those details or set its Repair Status to Cancelled, then cancel this Stock Entry."
				).format(doc.name, get_link_to_form("Asset Repair", repair)),
				title=_("Asset Repair Needs Review"),
			)


def on_cancel(doc, method=None):
	lines_by_repair = get_active_lines_by_repair(doc.name)
	if not lines_by_repair:
		return

	assets = sorted({line.asset for lines in lines_by_repair.values() for line in lines})
	lock_assets(assets)

	for repair_name in sorted(lines_by_repair):
		old_description = build_description(get_active_lines(repair_name))
		for line in lines_by_repair[repair_name]:
			frappe.db.set_value(
				LINE_DOCTYPE,
				line.name,
				{
					"status": "Reversed",
					"reversed_on": now_datetime(),
					"reversal_reason": _("Stock Entry {0} cancelled").format(doc.name),
				},
			)
		refresh_draft_after_reversal(repair_name, doc.name, old_description)


# ---------------------------------------------------------------------------
# Eligibility and grouping
# ---------------------------------------------------------------------------


def qualifies(doc):
	return doc.docstatus == 1 and doc.purpose == "Material Issue" and not doc.get("asset_repair")


def get_asset_rows(doc):
	"""Outgoing rows with an effective Asset. Row values win over header values."""
	posting_datetime = get_datetime(f"{doc.posting_date} {cstr(doc.posting_time)}")
	rows = []
	for item in doc.items:
		asset = item.get("asset") or doc.get("asset")
		if not item.s_warehouse or not asset:
			continue
		rows.append(
			frappe._dict(
				detail=item.name,
				idx=item.idx,
				stock_entry=doc.name,
				company=doc.company,
				asset=asset,
				project=item.get("project") or doc.get("project") or "",
				posting_datetime=posting_datetime,
				material_request=item.get("material_request"),
				item_code=item.item_code,
				s_warehouse=item.s_warehouse,
				stock_uom=item.stock_uom,
				stock_qty=item.transfer_qty,
				**{field: item.get(field) for field in COMMON_DIMENSIONS},
			)
		)
	return rows


def validate_assets(doc, rows):
	assets = frappe.get_all(
		"Asset",
		filters={"name": ["in", list({row.asset for row in rows})]},
		fields=["name", "company", "docstatus", "status"],
	)
	by_name = {asset.name: asset for asset in assets}
	for row in rows:
		asset = by_name.get(row.asset)
		if not asset or asset.docstatus != 1 or asset.status in REPAIRABLE_BLOCKED_STATUSES:
			frappe.throw(
				_(
					"Row {0}: Asset {1} is not a submitted, repairable asset, so no Asset Repair can be created for it. Correct the Asset on the row or clear it."
				).format(row.idx, row.asset),
				title=_("Asset Cannot Be Repaired"),
			)
		if asset.company != doc.company:
			frappe.throw(
				_("Row {0}: Asset {1} belongs to {2}, not {3}.").format(
					row.idx, row.asset, asset.company, doc.company
				),
				title=_("Asset Company Mismatch"),
			)


def lock_assets(assets):
	"""Serialize every repair change for these assets. Always lock in sorted order."""
	for asset in assets:
		frappe.db.get_value("Asset", asset, "name", for_update=True)


def drop_already_attributed(rows):
	"""A replayed event is a no-op. A row attributed elsewhere is an integrity error."""
	existing = {
		line.stock_entry_detail: line
		for line in frappe.get_all(
			LINE_DOCTYPE,
			filters={"stock_entry_detail": ["in", [row.detail for row in rows]]},
			fields=["stock_entry_detail", "asset", "project", "company", "asset_repair", "status"],
		)
	}
	new_rows = []
	for row in rows:
		line = existing.get(row.detail)
		if not line:
			new_rows.append(row)
			continue
		same_group = (line.asset, line.project or "", line.company) == (row.asset, row.project, row.company)
		if line.status != "Active" or not same_group:
			frappe.throw(
				_("Row {0} of Stock Entry {1} is already attributed to Asset Repair {2}.").format(
					row.idx, row.stock_entry, get_link_to_form("Asset Repair", line.asset_repair)
				),
				title=_("Duplicate Attribution"),
			)
	return new_rows


# ---------------------------------------------------------------------------
# Create or append
# ---------------------------------------------------------------------------


def attach_rows(doc, asset, project, rows):
	repair_name = find_open_repair(doc.company, asset, project)
	values = get_outgoing_values([row.detail for row in rows])

	if repair_name:
		repair = frappe.get_doc("Asset Repair", repair_name, for_update=True)
		if repair.docstatus != 0 or repair.repair_status != "Pending":
			repair_name = None

	if repair_name:
		old_description = build_description(get_active_lines(repair.name))
		insert_lines(rows, repair.name, values)
		refresh_description(repair, old_description)
		repair.flags.repair_service = True
		repair.save(ignore_permissions=True)
		repair.add_comment(
			"Info", _("Material Issue {0} added.").format(get_link_to_form("Stock Entry", doc.name))
		)
		return repair

	repair = make_repair(doc, asset, project, rows)
	repair.flags.repair_service = True
	repair.flags.repair_pending_lines = [
		frappe._dict(
			stock_entry_detail=row.detail,
			stock_entry=row.stock_entry,
			posting_datetime=row.posting_datetime,
		)
		for row in rows
	]
	repair.insert(ignore_permissions=True)
	insert_lines(rows, repair.name, values)
	repair.add_comment(
		"Info",
		_("Created from Material Issue {0}.").format(get_link_to_form("Stock Entry", doc.name)),
	)
	flag_manual_overlap(repair)
	return repair


def find_open_repair(company, asset, project):
	"""The single automatic Pending draft for this company, asset and project, if any."""
	candidates = frappe.get_all(
		"Asset Repair",
		filters={
			"company": company,
			"asset": asset,
			"project": project or ["is", "not set"],
			"custom_from_material_issue": 1,
			"docstatus": 0,
			"repair_status": "Pending",
		},
		pluck="name",
		order_by="name",
	)
	if not candidates:
		return None

	if len(candidates) > 1:
		frappe.throw(
			_(
				"Asset {0} has more than one open automatic Asset Repair for project {1}: {2}. Keep one and set the others to Cancelled, then submit again."
			).format(asset, project or _("(none)"), ", ".join(candidates)),
			title=_("Ambiguous Asset Repair"),
		)

	if frappe.db.get_value("Asset", asset, "status") != "Out of Order":
		frappe.throw(
			_(
				"Asset Repair {0} is Pending but Asset {1} is not Out of Order. Check the Asset Repair and the Asset status, then submit again."
			).format(get_link_to_form("Asset Repair", candidates[0]), asset),
			title=_("Asset Status Mismatch"),
		)

	return candidates[0]


def make_repair(doc, asset, project, rows):
	repair = frappe.new_doc("Asset Repair")
	repair.update(
		{
			"company": doc.company,
			"asset": asset,
			"project": project or None,
			"failure_date": get_failure_date(rows),
			"description": build_description(rows),
			"repair_status": "Pending",
			"stock_consumption": 0,
			"capitalize_repair_cost": 0,
		}
	)
	# Copy a dimension only when every row in the group agrees. Never invent one.
	for field in COMMON_DIMENSIONS:
		values = {row.get(field) for row in rows}
		if len(values) == 1 and (value := values.pop()) and repair.meta.has_field(field):
			repair.set(field, value)
	return repair


def get_failure_date(rows):
	"""The earliest Material Request date of the rows: the asset failed when the
	maintenance team asked for parts. Without a Material Request, the issue time."""
	requests = list({row.material_request for row in rows if row.material_request})
	dates = (
		frappe.get_all("Material Request", filters={"name": ["in", requests]}, pluck="transaction_date")
		if requests
		else []
	)
	return get_datetime(min(dates)) if dates else rows[0].posting_datetime


def refresh_description(repair, old_description):
	"""Rebuild the Description from the active lines, unless the workshop changed it."""
	description = (repair.description or "").strip()
	if description and description != old_description:
		return
	repair.description = build_description(get_active_lines(repair.name))


def show_repairs(repairs):
	"""Tell the user which Asset Repair each Asset of the Material Issue went to."""
	if not repairs:
		return
	details = frappe.get_all(
		"Asset Repair",
		filters={"name": ["in", repairs]},
		fields=["name", "asset", "asset_name"],
		order_by="name",
	)
	rows = "".join(
		"<li>{0}</li>".format(
			_("Asset {0}: Asset Repair {1}").format(
				get_link_to_form("Asset", repair.asset, escape_html(get_asset_label(repair))),
				get_link_to_form("Asset Repair", repair.name),
			)
		)
		for repair in details
	)
	frappe.msgprint(
		_("The spare parts on this Material Issue were added to these draft Asset Repairs:")
		+ f"<ul>{rows}</ul>",
		title=_("Asset Repair"),
		indicator="green",
	)


def get_asset_label(repair):
	if repair.asset_name and repair.asset_name != repair.asset:
		return f"{repair.asset}: {repair.asset_name}"
	return repair.asset


def insert_lines(rows, repair_name, values):
	for row in rows:
		frappe.get_doc(
			{
				"doctype": LINE_DOCTYPE,
				"status": "Active",
				"stock_entry": row.stock_entry,
				"stock_entry_detail": row.detail,
				"asset_repair": repair_name,
				"company": row.company,
				"asset": row.asset,
				"project": row.project or None,
				"cost_center": row.cost_center,
				"department": row.department,
				"posting_datetime": row.posting_datetime,
				"item_code": row.item_code,
				"s_warehouse": row.s_warehouse,
				"stock_uom": row.stock_uom,
				"stock_qty": row.stock_qty,
				"outgoing_value": values.get(row.detail),
			}
		).insert(ignore_permissions=True)


def flag_manual_overlap(repair):
	manual = frappe.get_all(
		"Asset Repair",
		filters={
			"asset": repair.asset,
			"custom_from_material_issue": 0,
			"docstatus": 0,
			"repair_status": "Pending",
		},
		pluck="name",
	)
	for name in manual:
		message = _("Asset {0} also has a manual pending Asset Repair {1}. Workshop review needed.").format(
			repair.asset, get_link_to_form("Asset Repair", name)
		)
		repair.add_comment("Info", message)
		frappe.get_doc("Asset Repair", name).add_comment(
			"Info",
			_("Automatic Asset Repair {0} was created for the same asset. Workshop review needed.").format(
				get_link_to_form("Asset Repair", repair.name)
			),
		)


# ---------------------------------------------------------------------------
# Cancellation and returns
# ---------------------------------------------------------------------------


def get_active_lines_by_repair(stock_entry):
	lines = frappe.get_all(
		LINE_DOCTYPE,
		filters={"stock_entry": stock_entry, "status": "Active"},
		fields=["name", "asset_repair", "asset"],
	)
	by_repair = defaultdict(list)
	for line in lines:
		by_repair[line.asset_repair].append(line)
	return by_repair


def has_other_sources(repair, stock_entry):
	return frappe.db.exists(
		LINE_DOCTYPE,
		{"asset_repair": repair, "status": "Active", "stock_entry": ["!=", stock_entry]},
	)


def refresh_draft_after_reversal(repair_name, stock_entry, old_description):
	repair = frappe.get_doc("Asset Repair", repair_name, for_update=True)
	if repair.docstatus != 0:
		# Cancelled repair: the line is retired, nothing else to update.
		return

	# Frappe checks links before validate runs, so the row pointing to the
	# cancelled entry must go before saving. validate then rebuilds the rest.
	repair.set(
		"custom_material_issue_details",
		[row for row in repair.custom_material_issue_details if row.stock_entry != stock_entry],
	)
	refresh_description(repair, old_description)
	retired = not frappe.db.exists(LINE_DOCTYPE, {"asset_repair": repair_name, "status": "Active"})
	if retired:
		repair.repair_status = "Cancelled"
	repair.flags.repair_service = True
	repair.save(ignore_permissions=True)

	message = _("Material Issue {0} cancelled and removed.").format(stock_entry)
	if retired:
		message += " " + _("No Material Issue remains, so the Repair Status was set to Cancelled.")
	repair.add_comment("Info", message)


def flag_return_for_review(doc):
	"""Returns carry no row-level link to the original issue row, so a return
	is never credited automatically. The workshop is told to review instead."""
	request = doc.get("custom_return_material_ref_doc")
	if not request:
		return
	source = frappe.db.get_value("Returned Material to Warehouse Request", request, "stock_entry_reference")
	if not source:
		return
	for repair in get_active_lines_by_repair(source):
		frappe.get_doc("Asset Repair", repair).add_comment(
			"Info",
			_(
				"Return {0} was submitted against Material Issue {1}. The spare parts cost was not changed automatically. Review it with Finance."
			).format(get_link_to_form("Stock Entry", doc.name), get_link_to_form("Stock Entry", source)),
		)
