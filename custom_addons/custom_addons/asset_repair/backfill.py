"""One-time backfill: create Asset Repairs for Material Issues submitted before
the automation was deployed.

It uses the same rules as a new submission. Rows already attributed are skipped,
so running it twice changes nothing. Each Stock Entry runs in its own savepoint:
one that fails is reported and the rest go on.

Each repair is created as Pending, so its asset goes Out of Order until the
workshop completes the repair.

Preview first (nothing is saved):
	bench --site <site> execute custom_addons.custom_addons.asset_repair.backfill.run
Then apply:
	bench --site <site> execute custom_addons.custom_addons.asset_repair.backfill.run --kwargs "{'apply': 1}"
"""

import frappe

from custom_addons.custom_addons.asset_repair.common import LINE_DOCTYPE
from custom_addons.custom_addons.asset_repair.material_issue import (
	attribute_issue,
	get_asset_rows,
	qualifies,
)


def run(apply=0, company=None, from_date=None, to_date=None):
	result = {"created_or_updated": {}, "would_process": [], "failed": {}}

	for name in get_candidates(company, from_date, to_date):
		doc = frappe.get_doc("Stock Entry", name)
		if not qualifies(doc) or not get_new_rows(doc):
			continue
		if not int(apply):
			result["would_process"].append(name)
			continue

		frappe.db.savepoint("asset_repair_backfill")
		try:
			result["created_or_updated"][name] = attribute_issue(doc)
		except Exception as e:
			frappe.db.rollback(save_point="asset_repair_backfill")
			frappe.clear_messages()
			result["failed"][name] = str(e)

	if int(apply):
		frappe.db.commit()
	print(frappe.as_json(result))
	return result


def get_candidates(company, from_date, to_date):
	filters = {"docstatus": 1, "purpose": "Material Issue"}
	if company:
		filters["company"] = company
	if from_date or to_date:
		filters["posting_date"] = ["between", [from_date or "1900-01-01", to_date or "2999-12-31"]]
	return frappe.get_all(
		"Stock Entry", filters=filters, pluck="name", order_by="posting_date, posting_time, name"
	)


def get_new_rows(doc):
	rows = get_asset_rows(doc)
	if not rows:
		return []
	done = set(
		frappe.get_all(
			LINE_DOCTYPE,
			filters={"stock_entry_detail": ["in", [row.detail for row in rows]]},
			pluck="stock_entry_detail",
		)
	)
	return [row for row in rows if row.detail not in done]
