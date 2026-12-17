# Custom Asset Depreciation Ledger
#
# Same logic as the core "Asset Depreciation Ledger" (erpnext), with:
#   1. Project Code and Project Name columns after Asset Name,
#      taken from Journal Entry.custom_project (blank when not set).
#   2. The per-row Depreciation Schedule query replaced by one batched query.

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.utils import cstr, flt


def execute(filters=None):
	filters = frappe._dict(filters or {})
	data = get_data(filters)
	add_project_details(data)
	return get_columns(), data


def get_data(filters):
	data = []
	depreciation_accounts = frappe.db.sql_list(
		"""select name from tabAccount
		where ifnull(account_type, '') = 'Depreciation'"""
	)

	filters_data = [
		["company", "=", filters.get("company")],
		["posting_date", ">=", filters.get("from_date")],
		["posting_date", "<=", filters.get("to_date")],
		["against_voucher_type", "=", "Asset"],
		["account", "in", depreciation_accounts],
		["is_cancelled", "=", 0],
	]

	if filters.get("asset"):
		filters_data.append(["against_voucher", "=", filters.get("asset")])

	if filters.get("asset_category"):
		assets = frappe.db.sql_list(
			"""select name from tabAsset
			where asset_category = %s and docstatus=1""",
			filters.get("asset_category"),
		)
		filters_data.append(["against_voucher", "in", assets])

	finance_book = get_finance_book(filters)
	if finance_book:
		or_filters_data = [["finance_book", "in", ["", finance_book]], ["finance_book", "is", "not set"]]
	else:
		or_filters_data = [["finance_book", "in", [""]], ["finance_book", "is", "not set"]]

	gl_entries = frappe.get_all(
		"GL Entry",
		filters=filters_data,
		or_filters=or_filters_data,
		fields=["against_voucher", "debit_in_account_currency as debit", "voucher_no", "posting_date"],
		order_by="against_voucher, posting_date",
	)

	if not gl_entries:
		return data

	unique_assets = list({d.against_voucher for d in gl_entries if d.against_voucher})
	unique_dates = list({d.posting_date for d in gl_entries if d.posting_date})

	assets_details = get_assets_details(unique_assets)
	schedule_accumulated = get_schedule_accumulated_map(unique_assets, unique_dates)

	for d in gl_entries:
		asset_data = assets_details.get(d.against_voucher)
		if not asset_data:
			continue

		if not asset_data.get("accumulated_depreciation_amount"):
			asset_data.accumulated_depreciation_amount = schedule_accumulated.get(
				(d.against_voucher, d.posting_date), 0
			)
		else:
			asset_data.accumulated_depreciation_amount += d.debit

		asset_data.opening_accumulated_depreciation = asset_data.accumulated_depreciation_amount - d.debit

		row = frappe._dict(asset_data)
		row.update(
			{
				"depreciation_amount": d.debit,
				"depreciation_date": d.posting_date,
				"value_after_depreciation": (
					flt(row.gross_purchase_amount) - flt(row.accumulated_depreciation_amount)
				),
				"depreciation_entry": d.voucher_no,
			}
		)
		data.append(row)

	return data


def get_finance_book(filters):
	company_fb = frappe.get_cached_value("Company", filters.get("company"), "default_finance_book")

	if filters.get("include_default_book_assets") and company_fb:
		if filters.get("finance_book") and cstr(filters.get("finance_book")) != cstr(company_fb):
			frappe.throw(_("To use a different finance book, please uncheck 'Include Default FB Assets'"))
		return company_fb
	if filters.get("finance_book"):
		return filters.get("finance_book")
	return None


def get_assets_details(assets):
	assets_details = {}

	fields = [
		"name as asset",
		"asset_name",
		"gross_purchase_amount",
		"opening_accumulated_depreciation",
		"asset_category",
		"status",
		"depreciation_method",
		"purchase_date",
		"cost_center",
	]

	for d in frappe.get_all("Asset", fields=fields, filters={"name": ("in", assets)}):
		assets_details.setdefault(d.asset, d)

	return assets_details


def get_schedule_accumulated_map(assets, dates):
	"""Return {(asset, schedule_date): accumulated_depreciation_amount} in one query."""
	if not assets or not dates:
		return {}

	AssetDepreciationSchedule = DocType("Asset Depreciation Schedule")
	DepreciationSchedule = DocType("Depreciation Schedule")
	rows = (
		frappe.qb.from_(DepreciationSchedule)
		.join(AssetDepreciationSchedule)
		.on(DepreciationSchedule.parent == AssetDepreciationSchedule.name)
		.select(
			AssetDepreciationSchedule.asset,
			DepreciationSchedule.schedule_date,
			DepreciationSchedule.accumulated_depreciation_amount,
		)
		.where(
			(AssetDepreciationSchedule.asset.isin(assets))
			& (DepreciationSchedule.parenttype == "Asset Depreciation Schedule")
			& (DepreciationSchedule.schedule_date.isin(dates))
		)
	).run(as_dict=True)

	result = {}
	for r in rows:
		result.setdefault((r.asset, r.schedule_date), r.accumulated_depreciation_amount)
	return result


def add_project_details(data):
	"""Set project_code and project_name on each row from Journal Entry.custom_project."""
	if not data:
		return

	je_names = list({row.get("depreciation_entry") for row in data if row.get("depreciation_entry")})
	project_by_je = get_project_by_journal_entry(je_names)

	project_names = {}
	if project_by_je:
		project_names = dict(
			frappe.get_all(
				"Project",
				filters={"name": ["in", list(set(project_by_je.values()))]},
				fields=["name", "project_name"],
				as_list=True,
			)
		)

	for row in data:
		project = project_by_je.get(row.get("depreciation_entry"))
		row["project_code"] = project or ""
		row["project_name"] = project_names.get(project) or ""


def get_project_by_journal_entry(je_names):
	# custom_project is a custom field, so do not fail if it is missing on a site.
	if not je_names or not frappe.db.has_column("Journal Entry", "custom_project"):
		return {}

	return {
		je.name: je.custom_project
		for je in frappe.get_all(
			"Journal Entry",
			filters={"name": ["in", je_names]},
			fields=["name", "custom_project"],
		)
		if je.custom_project
	}


def get_columns():
	return [
		{
			"label": _("Asset"),
			"fieldname": "asset",
			"fieldtype": "Link",
			"options": "Asset",
			"width": 120,
		},
		{
			"label": _("Asset Name"),
			"fieldname": "asset_name",
			"fieldtype": "Data",
			"width": 140,
		},
		{
			"label": _("Project Code"),
			"fieldname": "project_code",
			"fieldtype": "Link",
			"options": "Project",
			"width": 120,
		},
		{
			"label": _("Project Name"),
			"fieldname": "project_name",
			"fieldtype": "Data",
			"width": 160,
		},
		{
			"label": _("Depreciation Date"),
			"fieldname": "depreciation_date",
			"fieldtype": "Date",
			"width": 120,
		},
		{
			"label": _("Purchase Amount"),
			"fieldname": "gross_purchase_amount",
			"fieldtype": "Currency",
			"width": 120,
		},
		{
			"label": _("Opening Accumulated Depreciation"),
			"fieldname": "opening_accumulated_depreciation",
			"fieldtype": "Currency",
			"width": 140,
		},
		{
			"label": _("Depreciation Amount"),
			"fieldname": "depreciation_amount",
			"fieldtype": "Currency",
			"width": 140,
		},
		{
			"label": _("Accumulated Depreciation Amount"),
			"fieldname": "accumulated_depreciation_amount",
			"fieldtype": "Currency",
			"width": 210,
		},
		{
			"label": _("Value After Depreciation"),
			"fieldname": "value_after_depreciation",
			"fieldtype": "Currency",
			"width": 180,
		},
		{
			"label": _("Depreciation Entry"),
			"fieldname": "depreciation_entry",
			"fieldtype": "Link",
			"options": "Journal Entry",
			"width": 140,
		},
		{
			"label": _("Asset Category"),
			"fieldname": "asset_category",
			"fieldtype": "Link",
			"options": "Asset Category",
			"width": 120,
		},
		{
			"label": _("Cost Center"),
			"fieldtype": "Link",
			"fieldname": "cost_center",
			"options": "Cost Center",
			"width": 100,
		},
		{"label": _("Current Status"), "fieldname": "status", "fieldtype": "Data", "width": 120},
		{"label": _("Purchase Date"), "fieldname": "purchase_date", "fieldtype": "Date", "width": 120},
	]
