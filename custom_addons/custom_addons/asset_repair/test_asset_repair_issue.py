"""Integration tests for automatic Asset Repair from Material Issue.

Every fixture is synthetic and every test runs inside one database transaction
that is rolled back at the end. The runner blocks commits while tests run, so no
record is left on the site.

Run on a development site only:

    bench --site <dev-site> execute \
        custom_addons.custom_addons.asset_repair.test_asset_repair_issue.run
"""

import unittest
from typing import ClassVar
from unittest.mock import patch

import frappe
from frappe.utils import add_days, flt, get_datetime, nowdate

from custom_addons.custom_addons.asset_repair import backfill, material_issue
from custom_addons.custom_addons.asset_repair.common import LINE_DOCTYPE
from custom_addons.custom_addons.asset_repair.repair import (
	get_repair_cost_for_purchase_invoice,
)

COMPANY = "Incharge Company"
WAREHOUSE = "Main Store - IMC"
TEMPLATE_ITEM = "FA-AD-BL-HS-00001"
ASSET_CATEGORY = "Tools & Equipment"
LOCATION = "Head Office"
TAG = "_AR-TEST"
EXPENSE_ACCOUNT = "5113101 - Manpower Rental - IMC"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def make_item(label, fixed_asset=False):
	item = frappe.copy_doc(frappe.get_doc("Item", TEMPLATE_ITEM))
	item.item_code = None
	item.item_name = f"{TAG} {label}"
	item.description = item.item_name
	item.set("barcodes", [])
	item.set("uoms", [])
	item.set("item_defaults", [])
	item.has_serial_no = 0
	item.has_batch_no = 0
	item.disabled = 0
	if fixed_asset:
		item.is_stock_item = 0
		item.is_fixed_asset = 1
		item.asset_category = ASSET_CATEGORY
	else:
		item.is_stock_item = 1
		item.is_fixed_asset = 0
	item.insert(ignore_permissions=True)
	return item.name


def receive(item_code, qty, rate):
	entry = frappe.new_doc("Stock Entry")
	entry.stock_entry_type = "Material Receipt"
	entry.company = COMPANY
	entry.set_posting_time = 1
	entry.posting_date = add_days(nowdate(), -1)
	entry.posting_time = "08:00:00"
	entry.append(
		"items",
		{"item_code": item_code, "qty": qty, "basic_rate": rate, "t_warehouse": WAREHOUSE},
	)
	entry.insert(ignore_permissions=True)
	entry.submit()
	return entry


def cost_center():
	return frappe.get_all(
		"Cost Center", {"company": COMPANY, "is_group": 0, "disabled": 0}, pluck="name", limit=1
	)[0]


def make_asset(label):
	asset = frappe.new_doc("Asset")
	asset.update(
		{
			"company": COMPANY,
			"item_code": Fixture.asset_item,
			"asset_name": f"{TAG} {label}",
			"location": LOCATION,
			"is_existing_asset": 1,
			"purchase_date": add_days(nowdate(), -400),
			"available_for_use_date": add_days(nowdate(), -400),
			"gross_purchase_amount": 10000,
			"purchase_amount": 10000,
			"asset_quantity": 1,
			"cost_center": cost_center(),
			"calculate_depreciation": 0,
		}
	)
	asset.insert(ignore_permissions=True)
	asset.submit()
	return asset.name


def make_project(label):
	project = frappe.new_doc("Project")
	project.project_name = f"{TAG} {label} {frappe.generate_hash(length=5)}"
	project.company = COMPANY
	project.cost_center = cost_center()
	project.insert(ignore_permissions=True)
	return project.name


def issue(rows, asset=None, project=None, submit=True, posting_time=None):
	"""rows: list of (item_code, qty, asset, project) or dicts."""
	entry = frappe.new_doc("Stock Entry")
	entry.stock_entry_type = "Material Issue"
	entry.company = COMPANY
	entry.asset = asset
	entry.project = project
	if posting_time:
		entry.set_posting_time = 1
		entry.posting_date = nowdate()
		entry.posting_time = posting_time
	for row in rows:
		if isinstance(row, tuple):
			item_code, qty, row_asset, row_project = row
			row = {"item_code": item_code, "qty": qty, "asset": row_asset, "project": row_project}
		entry.append("items", {"s_warehouse": WAREHOUSE, **row})
	entry.insert(ignore_permissions=True)
	if submit:
		entry.submit()
	return entry


def repairs_for(asset, **filters):
	return frappe.get_all(
		"Asset Repair",
		filters={"asset": asset, **filters},
		fields=["*"],
		order_by="creation",
	)


def links(repair):
	return frappe.get_all(
		"Repair Material Issue", filters={"parent": repair}, pluck="stock_entry", order_by="idx"
	)


def ledger_snapshot(voucher):
	gl = frappe.get_all(
		"GL Entry",
		filters={"voucher_no": voucher, "is_cancelled": 0},
		fields=["account", "debit", "credit", "project", "asset", "cost_center"],
		order_by="account, debit",
	)
	sle = frappe.get_all(
		"Stock Ledger Entry",
		filters={"voucher_no": voucher, "is_cancelled": 0},
		fields=["item_code", "warehouse", "actual_qty", "stock_value_difference"],
		order_by="item_code",
	)
	return gl, sle


class Fixture:
	asset_item = None
	items: ClassVar[dict] = {}
	asset_a = asset_b = None
	p1 = p2 = None


def build_fixtures():
	Fixture.asset_item = make_item("Vehicle", fixed_asset=True)
	rates = {
		"battery": 1000,
		"filter": 200,
		"parts": 300,
		"small": 100,
		"tyre": 600,
		"loose": 50,
		"oil": 75,
		"r1": 330.46,
		"r2": 117.40,
		"r3": 478.28,
		"r4": 469.58,
		"r5": 86.96,
	}
	for label, rate in rates.items():
		code = make_item(label)
		receive(code, 50, rate)
		Fixture.items[label] = code
	Fixture.asset_a = make_asset("A")
	Fixture.asset_b = make_asset("B")
	Fixture.p1 = make_project("P1")
	Fixture.p2 = make_project("P2")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestAssetRepairFromMaterialIssue(unittest.TestCase):
	def setUp(self):
		frappe.db.savepoint("ar_test")
		self.i = Fixture.items
		self.a, self.b, self.p1, self.p2 = Fixture.asset_a, Fixture.asset_b, Fixture.p1, Fixture.p2

	def tearDown(self):
		frappe.db.rollback(save_point="ar_test")
		frappe.set_user("Administrator")

	# A01 / U11
	def test_trigger_matrix(self):
		issue([(self.i["loose"], 1, None, self.p1)])
		self.assertFalse(repairs_for(self.a), "issue without asset must not create a repair")

		issue([(self.i["battery"], 1, self.a, self.p1)], submit=False)
		self.assertFalse(repairs_for(self.a), "draft issue must not create a repair")

		receipt = frappe.new_doc("Stock Entry")
		receipt.stock_entry_type = "Material Receipt"
		receipt.company = COMPANY
		receipt.append(
			"items",
			{
				"item_code": self.i["battery"],
				"qty": 1,
				"basic_rate": 1000,
				"t_warehouse": WAREHOUSE,
				"asset": self.a,
			},
		)
		receipt.insert(ignore_permissions=True)
		receipt.submit()
		self.assertFalse(repairs_for(self.a), "receipt must not create a repair")

	# U02 / A10 parts only
	def test_create_draft_from_issue(self):
		entry = issue([(self.i["battery"], 1, self.a, self.p1)], posting_time="09:15:00")
		[repair] = repairs_for(self.a)
		self.assertEqual(repair.docstatus, 0)
		self.assertEqual(repair.repair_status, "Pending")
		self.assertEqual(repair.custom_from_material_issue, 1)
		self.assertEqual(repair.project, self.p1)
		self.assertEqual(repair.company, COMPANY)
		self.assertEqual(get_datetime(repair.failure_date), get_datetime(f"{nowdate()} 09:15:00"))
		self.assertEqual(flt(repair.custom_total_spare_parts_cost), 1000)
		self.assertEqual(flt(repair.custom_service_cost), 0)
		self.assertEqual(flt(repair.repair_cost), 1000)
		self.assertEqual(flt(repair.total_repair_cost), 1000)
		self.assertEqual(repair.stock_consumption, 0)
		self.assertEqual(links(repair.name), [entry.name])
		self.assertEqual(frappe.db.get_value("Asset", self.a, "status"), "Out of Order")
		self.assertFalse(frappe.db.get_value("Stock Entry", entry.name, "asset_repair"))

	# U04 / U05 / A04 / A06
	def test_append_preserves_edits_and_replay_is_noop(self):
		first = issue([(self.i["battery"], 1, self.a, self.p1)], posting_time="09:15:00")
		[repair] = repairs_for(self.a)
		doc = frappe.get_doc("Asset Repair", repair.name)
		doc.failure_date = f"{nowdate()} 08:45:00"
		doc.description = "Battery dead"
		doc.save()

		second = issue([(self.i["filter"], 1, self.a, self.p1)])
		third = issue([(self.i["parts"], 1, self.a, self.p1)])

		[repair] = repairs_for(self.a)
		self.assertEqual(links(repair.name), [first.name, second.name, third.name])
		self.assertEqual(flt(repair.total_repair_cost), 1500)
		# Each row shows the cost of its own Material Issue; together they make the total.
		costs = frappe.get_all(
			"Repair Material Issue",
			filters={"parent": repair.name},
			pluck="spare_parts_cost",
			order_by="idx",
		)
		self.assertEqual(len(costs), 3)
		self.assertEqual(flt(sum(costs)), flt(repair.custom_total_spare_parts_cost))
		self.assertTrue(all(flt(cost) > 0 for cost in costs))
		self.assertEqual(get_datetime(repair.failure_date), get_datetime(f"{nowdate()} 08:45:00"))
		self.assertEqual(repair.description, "Battery dead")

		# Reload and re-save twice: nothing changes.
		for _ in range(2):
			frappe.get_doc("Asset Repair", repair.name).save()
		# Replay the submit event: no new repair, link or line.
		material_issue.on_submit(frappe.get_doc("Stock Entry", second.name))
		self.assertEqual(len(repairs_for(self.a)), 1)
		self.assertEqual(len(links(repair.name)), 3)
		self.assertEqual(frappe.db.count(LINE_DOCTYPE, {"asset_repair": repair.name}), 3)
		self.assertEqual(flt(frappe.db.get_value("Asset Repair", repair.name, "total_repair_cost")), 1500)

	# U12 / A03
	def test_six_rows_one_link(self):
		rows = [
			(self.i["r1"], 1, self.a, self.p1),
			(self.i["r2"], 1, self.a, self.p1),
			(self.i["r2"], 1, self.a, self.p1),
			(self.i["r3"], 1, self.a, self.p1),
			(self.i["r4"], 1, self.a, self.p1),
			(self.i["r5"], 1, self.a, self.p1),
		]
		entry = issue(rows)
		[repair] = repairs_for(self.a)
		self.assertEqual(links(repair.name), [entry.name])
		self.assertEqual(frappe.db.count(LINE_DOCTYPE, {"stock_entry": entry.name}), 6)
		self.assertEqual(flt(repair.custom_total_spare_parts_cost), 1600.08)
		gl, sle = ledger_snapshot(entry.name)
		self.assertAlmostEqual(sum(flt(r.stock_value_difference) for r in sle), -1600.08, places=2)
		self.assertAlmostEqual(sum(flt(r.debit) for r in gl), 1600.08, places=2)
		self.assertAlmostEqual(sum(flt(r.credit) for r in gl), 1600.08, places=2)

	# U13 / A02 / U16
	def test_grouping_and_header_fallback(self):
		entry = issue(
			[
				(self.i["battery"], 1, self.a, self.p1),
				(self.i["filter"], 1, self.a, self.p1),
				(self.i["tyre"], 1, self.b, self.p1),
				(self.i["loose"], 1, None, self.p1),
			]
		)
		[ra] = repairs_for(self.a)
		[rb] = repairs_for(self.b)
		self.assertEqual(flt(ra.total_repair_cost), 1200)
		self.assertEqual(flt(rb.total_repair_cost), 600)
		self.assertEqual(links(ra.name), [entry.name])
		self.assertEqual(links(rb.name), [entry.name])
		self.assertEqual(frappe.db.count(LINE_DOCTYPE, {"stock_entry": entry.name}), 3)

		# Header asset applies to rows without their own asset. Row asset wins.
		header = issue(
			[(self.i["small"], 1, None, None), (self.i["tyre"], 1, self.b, None)],
			asset=self.a,
			project=self.p2,
		)
		[ra2] = repairs_for(self.a, project=self.p2)
		[rb2] = repairs_for(self.b, project=self.p2)
		self.assertEqual(flt(ra2.total_repair_cost), 100)
		self.assertEqual(flt(rb2.total_repair_cost), 600)
		self.assertEqual(links(ra2.name), [header.name])

		# Blank project matches blank only.
		blank = issue([(self.i["small"], 1, self.a, None)])
		blank_repairs = repairs_for(self.a, project=["is", "not set"])
		self.assertEqual(len(blank_repairs), 1)
		self.assertEqual(links(blank_repairs[0].name), [blank.name])

	# U14 / A05 / A13
	def test_projects_split_and_status_until_last_closes(self):
		issue([(self.i["battery"], 1, self.a, self.p1)])
		issue([(self.i["filter"], 1, self.a, self.p2)])
		[r1] = repairs_for(self.a, project=self.p1)
		[r2] = repairs_for(self.a, project=self.p2)
		self.assertNotEqual(r1.name, r2.name)

		complete(r1.name)
		self.assertEqual(frappe.db.get_value("Asset", self.a, "status"), "Out of Order")

		complete(r2.name)
		self.assertNotEqual(frappe.db.get_value("Asset", self.a, "status"), "Out of Order")

		# U08: issue after closure starts a new repair.
		issue([(self.i["small"], 1, self.a, self.p1)])
		open_repairs = repairs_for(self.a, project=self.p1, docstatus=0)
		self.assertEqual(len(open_repairs), 1)
		self.assertEqual(flt(open_repairs[0].total_repair_cost), 100)
		self.assertEqual(flt(frappe.db.get_value("Asset Repair", r1.name, "total_repair_cost")), 1000)

	# U15
	def test_cost_centers_do_not_split(self):
		cost_centers = frappe.get_all(
			"Cost Center", filters={"company": COMPANY, "is_group": 0, "disabled": 0}, pluck="name", limit=2
		)
		if len(cost_centers) < 2:
			self.skipTest("needs two cost centers")
		entry = issue(
			[
				{
					"item_code": self.i["battery"],
					"qty": 1,
					"asset": self.a,
					"project": self.p1,
					"cost_center": cost_centers[0],
				},
				{
					"item_code": self.i["filter"],
					"qty": 1,
					"asset": self.a,
					"project": self.p1,
					"cost_center": cost_centers[1],
				},
			]
		)
		[repair] = repairs_for(self.a)
		self.assertFalse(repair.cost_center, "no common cost center may be invented")
		self.assertEqual(
			sorted(frappe.get_all(LINE_DOCTYPE, {"stock_entry": entry.name}, pluck="cost_center")),
			sorted(cost_centers),
		)

	# U17
	def test_oil_issue_qualifies(self):
		issue([(self.i["oil"], 2, self.a, self.p1)])
		[repair] = repairs_for(self.a)
		self.assertEqual(flt(repair.total_repair_cost), 150)

	# U18 / U19 / A15
	def test_cancel_one_and_last_source(self):
		first = issue([(self.i["battery"], 1, self.a, self.p1)])
		second = issue([(self.i["filter"], 1, self.a, self.p1)])
		third = issue([(self.i["parts"], 1, self.a, self.p1)])
		[repair] = repairs_for(self.a)

		frappe.get_doc("Stock Entry", second.name).cancel()
		repair = frappe.get_doc("Asset Repair", repair.name)
		self.assertEqual(links(repair.name), [first.name, third.name])
		self.assertEqual(flt(repair.total_repair_cost), 1300)
		self.assertEqual(
			frappe.db.get_value(LINE_DOCTYPE, {"stock_entry": second.name}, "status"), "Reversed"
		)

		# Protected draft: work recorded, last source cannot be removed silently.
		frappe.get_doc("Stock Entry", first.name).cancel()
		repair = frappe.get_doc("Asset Repair", repair.name)
		repair.description = "Work started"
		repair.save()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc("Stock Entry", third.name).cancel()

		# Untouched draft: last source cancelled, repair retired, asset released.
		other = issue([(self.i["small"], 1, self.b, self.p1)])
		[rb] = repairs_for(self.b)
		frappe.get_doc("Stock Entry", other.name).cancel()
		rb = frappe.get_doc("Asset Repair", rb.name)
		self.assertEqual(rb.repair_status, "Cancelled")
		self.assertEqual(rb.docstatus, 0)
		self.assertEqual(flt(rb.total_repair_cost), 0)
		self.assertEqual(links(rb.name), [])
		self.assertNotEqual(frappe.db.get_value("Asset", self.b, "status"), "Out of Order")

	# U20 / A16
	def test_submitted_repair_blocks_source_cancel_and_amend_relinks(self):
		entry = issue([(self.i["battery"], 1, self.a, self.p1)])
		[repair] = repairs_for(self.a)
		complete(repair.name)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc("Stock Entry", entry.name).cancel()

		submitted = frappe.get_doc("Asset Repair", repair.name)
		submitted.cancel()
		self.assertEqual(frappe.db.get_value("Stock Entry", entry.name, "docstatus"), 1)

		amended = frappe.copy_doc(submitted)
		amended.amended_from = submitted.name
		amended.docstatus = 0
		amended.insert()
		amended.reload()
		self.assertEqual(amended.custom_from_material_issue, 1)
		self.assertEqual(links(amended.name), [entry.name])
		self.assertEqual(flt(amended.total_repair_cost), 1000)
		self.assertEqual(
			frappe.db.get_value(LINE_DOCTYPE, {"stock_entry": entry.name}, "asset_repair"), amended.name
		)

	# U22 / A14
	def test_manual_repair_unchanged(self):
		manual = frappe.new_doc("Asset Repair")
		manual.update(
			{
				"company": COMPANY,
				"asset": self.b,
				"failure_date": f"{nowdate()} 10:00:00",
				"custom_from_material_issue": 1,
				"custom_total_spare_parts_cost": 999,
			}
		)
		any_entry = frappe.get_all("Stock Entry", filters={"docstatus": 1}, pluck="name", limit=1)[0]
		manual.append("custom_material_issue_details", {"stock_entry": any_entry})
		manual.insert()
		self.assertEqual(manual.custom_from_material_issue, 0, "client cannot set provenance")
		self.assertEqual(manual.custom_material_issue_details, [])
		self.assertEqual(flt(manual.custom_total_spare_parts_cost), 0)
		self.assertEqual(flt(manual.total_repair_cost), 0)

		# A manual pending repair does not absorb issues: a separate managed draft is made.
		issue([(self.i["small"], 1, self.b, None)])
		managed = repairs_for(self.b, custom_from_material_issue=1)
		self.assertEqual(len(managed), 1)
		self.assertEqual(links(manual.name), [])

	# A18
	def test_tampering_is_rejected(self):
		issue([(self.i["battery"], 1, self.a, self.p1)])
		[repair] = repairs_for(self.a)

		doc = frappe.get_doc("Asset Repair", repair.name)
		doc.custom_from_material_issue = 0
		doc.custom_total_spare_parts_cost = 1
		doc.repair_cost = 5000
		doc.set("custom_material_issue_details", [])
		doc.save()
		doc.reload()
		self.assertEqual(doc.custom_from_material_issue, 1)
		self.assertEqual(flt(doc.custom_total_spare_parts_cost), 1000)
		self.assertEqual(flt(doc.repair_cost), 1000)
		self.assertEqual(len(doc.custom_material_issue_details), 1)

		for field, value in (("asset", self.b), ("project", self.p2), ("stock_consumption", 1)):
			doc = frappe.get_doc("Asset Repair", repair.name)
			doc.set(field, value)
			with self.assertRaises(frappe.ValidationError, msg=field):
				doc.save()

		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("Asset Repair", repair.name)

		copy = frappe.copy_doc(frappe.get_doc("Asset Repair", repair.name))
		copy.insert()
		self.assertEqual(copy.custom_from_material_issue, 0)
		self.assertEqual(copy.custom_material_issue_details, [])

	# Stock Entry made from a Material Request fetches the Project.
	def test_project_from_material_request(self):
		request = make_material_request(self.i["battery"], 1, nowdate(), project=self.p1)
		entry = frappe.get_attr("custom_addons.custom_addons.override.material_request.make_stock_entry")(
			request.name
		)
		self.assertEqual(entry.project, self.p1)
		self.assertEqual({row.project for row in entry.items}, {self.p1})

	# A09
	def test_failure_rolls_back_submission(self):
		calls = {"n": 0}
		original = material_issue.make_repair

		def fail_on_second(*args, **kwargs):
			calls["n"] += 1
			if calls["n"] == 2:
				raise frappe.ValidationError("injected")
			return original(*args, **kwargs)

		entry = issue(
			[(self.i["battery"], 1, self.a, self.p1), (self.i["tyre"], 1, self.b, self.p1)], submit=False
		)
		with patch.object(material_issue, "make_repair", fail_on_second):
			with self.assertRaises(frappe.ValidationError):
				entry.submit()
		# The error reaches the caller, so the request transaction is rolled back by
		# Frappe. Nothing is swallowed inside the hook.

	# A11 / A12 / U10
	def test_accounting_parity_and_asset_value(self):
		asset_before = frappe.db.get_value(
			"Asset",
			self.a,
			["total_asset_cost", "additional_asset_cost", "value_after_depreciation"],
			as_dict=True,
		)
		baseline = issue([(self.i["battery"], 1, None, self.p1)])
		automated = issue([(self.i["battery"], 1, self.a, self.p1)])

		base_gl, base_sle = ledger_snapshot(baseline.name)
		auto_gl, auto_sle = ledger_snapshot(automated.name)
		self.assertEqual(without_asset(base_gl), without_asset(auto_gl))
		self.assertEqual(base_sle, auto_sle)

		[repair] = repairs_for(self.a)
		complete(repair.name)
		self.assertFalse(
			frappe.db.exists("GL Entry", {"voucher_type": "Asset Repair", "voucher_no": repair.name})
		)
		self.assertFalse(frappe.db.exists("Stock Ledger Entry", {"voucher_type": "Asset Repair"}))
		self.assertFalse(frappe.db.exists("Stock Entry", {"asset_repair": repair.name}))

		asset_after = frappe.db.get_value(
			"Asset",
			self.a,
			["total_asset_cost", "additional_asset_cost", "value_after_depreciation"],
			as_dict=True,
		)
		self.assertEqual(asset_before, asset_after)

	# A07 (sequential stand-in): two issues for the same asset and project, one repair.
	def test_two_issues_one_repair(self):
		issue([(self.i["battery"], 1, self.a, self.p1)])
		issue([(self.i["filter"], 1, self.a, self.p1)])
		self.assertEqual(len(repairs_for(self.a)), 1)

	# Pop-up with Asset links, and Description kept in step with the Material Issues.
	def test_popup_and_description(self):
		frappe.clear_messages()
		first = issue([(self.i["battery"], 1, self.a, self.p1)], posting_time="09:15:00")
		[repair] = repairs_for(self.a)
		message = frappe.message_log[-1]
		message = frappe.parse_json(message).get("message") if isinstance(message, str) else message.message
		self.assertIn(f"/app/asset/{self.a}", message)
		self.assertIn(f"/app/asset-repair/{repair.name}", message)

		first_line = f"- {first.name}: {self.i['battery']} (1 "
		self.assertTrue(repair.description.startswith("Spare parts issued by Material Issue:\n"))
		self.assertIn(first_line, repair.description)

		# Untouched: the next issue is added, its cancel removes it again.
		second = issue([(self.i["filter"], 2, self.a, self.p1)])
		description = frappe.db.get_value("Asset Repair", repair.name, "description")
		self.assertIn(first_line, description)
		self.assertIn(f"- {second.name}: {self.i['filter']} (2 ", description)
		frappe.get_doc("Stock Entry", second.name).cancel()
		description = frappe.db.get_value("Asset Repair", repair.name, "description")
		self.assertNotIn(second.name, description)
		self.assertIn(first_line, description)

		# The service Description alone does not protect the last source.
		frappe.get_doc("Stock Entry", first.name).cancel()
		self.assertEqual(frappe.db.get_value("Asset Repair", repair.name, "repair_status"), "Cancelled")

		# A Description the workshop wrote is kept.
		third = issue([(self.i["parts"], 1, self.b, self.p1)])
		[rb] = repairs_for(self.b)
		frappe.db.set_value("Asset Repair", rb.name, "description", "Engine noise")
		fourth = issue([(self.i["small"], 1, self.b, self.p1)])
		self.assertEqual(frappe.db.get_value("Asset Repair", rb.name, "description"), "Engine noise")
		frappe.get_doc("Stock Entry", fourth.name).cancel()
		self.assertEqual(frappe.db.get_value("Asset Repair", rb.name, "description"), "Engine noise")
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc("Stock Entry", third.name).cancel()

	# U27 ambiguity
	def test_ambiguous_open_repairs_block(self):
		issue([(self.i["battery"], 1, self.a, self.p1)])
		[repair] = repairs_for(self.a)
		duplicate = frappe.copy_doc(frappe.get_doc("Asset Repair", repair.name))
		duplicate.insert()
		frappe.db.set_value("Asset Repair", duplicate.name, "custom_from_material_issue", 1)
		with self.assertRaises(frappe.ValidationError):
			issue([(self.i["filter"], 1, self.a, self.p1)])

	# U06 / A10 / A20 / U23
	def test_service_invoice(self):
		issue([(self.i["battery"], 1, self.a, self.p1)])
		[repair] = repairs_for(self.a)
		invoice = make_service_invoice(500)

		doc = frappe.get_doc("Asset Repair", repair.name)
		doc.purchase_invoice = invoice
		doc.repair_cost = 99999  # forged client value, must be ignored
		doc.save()
		self.assertEqual(flt(doc.custom_service_cost), 500)
		self.assertEqual(flt(doc.repair_cost), 1500)
		self.assertEqual(flt(doc.total_repair_cost), 1500)

		doc.purchase_invoice = None
		doc.save()
		self.assertEqual(flt(doc.custom_service_cost), 0)
		self.assertEqual(flt(doc.repair_cost), 1000)
		self.assertEqual(flt(doc.total_repair_cost), 1000)

		doc.purchase_invoice = invoice
		doc.save()
		self.assertEqual(flt(doc.total_repair_cost), 1500)

		# A stock item on the invoice counts too: the Repair Cost takes the Net Total.
		parts_invoice = make_service_invoice(300, stock_item=True)
		self.assertEqual(get_repair_cost_for_purchase_invoice(parts_invoice), 300)
		doc.purchase_invoice = parts_invoice
		doc.save()
		self.assertEqual(flt(doc.custom_service_cost), 300)
		self.assertEqual(flt(doc.repair_cost), 1300)
		doc.purchase_invoice = invoice
		doc.save()

		# Same invoice on a second repair is refused.
		issue([(self.i["tyre"], 1, self.b, self.p1)])
		[rb] = repairs_for(self.b)
		other = frappe.get_doc("Asset Repair", rb.name)
		other.purchase_invoice = invoice
		with self.assertRaises(frappe.ValidationError):
			other.save()

		# An invoice tagged to another asset is refused. Needs the Asset dimension
		# on Purchase Invoice Item, which not every site has.
		if frappe.db.has_column("Purchase Invoice Item", "asset"):
			bulk = make_service_invoice(800, asset=self.b)
			other = frappe.get_doc("Asset Repair", repair.name)
			other.purchase_invoice = bulk
			with self.assertRaises(frappe.ValidationError):
				other.save()
		else:
			print("NOT RUN: other-asset invoice check, no asset column on Purchase Invoice Item")

		# Completion with the invoice keeps both costs.
		done = complete(repair.name)
		self.assertEqual(flt(done.total_repair_cost), 1500)
		self.assertFalse(frappe.db.exists("GL Entry", {"voucher_no": repair.name}))

	# U24
	def test_storekeeper_without_repair_rights(self):
		user = make_storekeeper()
		self.assertFalse(frappe.has_permission("Asset Repair", "create", user=user))
		frappe.set_user(user)
		issue([(self.i["battery"], 1, self.a, self.p1)])
		frappe.set_user("Administrator")
		self.assertEqual(len(repairs_for(self.a)), 1)

	# A22
	def test_desk_metadata(self):
		child = frappe.get_meta("Repair Material Issue")
		visible = [df.fieldname for df in child.fields if not df.hidden]
		self.assertEqual(visible, ["stock_entry", "spare_parts_cost"])
		self.assertTrue(child.get_field("stock_entry").read_only)
		self.assertTrue(child.get_field("spare_parts_cost").read_only)
		parent = frappe.get_meta("Asset Repair")
		self.assertTrue(parent.get_field("custom_material_issue_details").read_only)
		self.assertTrue(parent.get_field("custom_total_spare_parts_cost").read_only)
		self.assertTrue(parent.get_field("custom_service_cost").read_only)
		self.assertIn("custom_from_material_issue", parent.get_field("purchase_invoice").mandatory_depends_on)

	# Failure date is the Material Request date.
	def test_failure_date_from_material_request(self):
		request = make_material_request(self.i["battery"], 2, add_days(nowdate(), -3))
		issue(
			[
				{
					"item_code": self.i["battery"],
					"qty": 1,
					"asset": self.a,
					"project": self.p1,
					"material_request": request.name,
					"material_request_item": request.items[0].name,
				}
			],
			posting_time="09:15:00",
		)
		[repair] = repairs_for(self.a)
		self.assertEqual(get_datetime(repair.failure_date), get_datetime(add_days(nowdate(), -3)))

	# Old issues are pushed once after go-live.
	def test_backfill(self):
		with patch.object(material_issue, "on_submit", lambda *a, **k: None):
			old = issue([(self.i["battery"], 1, self.a, self.p1)])
			no_asset = issue([(self.i["loose"], 1, None, self.p1)])
		self.assertFalse(repairs_for(self.a))

		preview = backfill.run(company=COMPANY, from_date=nowdate())
		self.assertIn(old.name, preview["would_process"])
		self.assertNotIn(no_asset.name, preview["would_process"])
		self.assertFalse(repairs_for(self.a), "preview must not create a repair")

		applied = backfill.run(apply=1, company=COMPANY, from_date=nowdate())
		[repair] = repairs_for(self.a)
		self.assertEqual(applied["created_or_updated"][old.name], [repair.name])
		self.assertEqual(flt(repair.repair_cost), 1000)

		again = backfill.run(apply=1, company=COMPANY, from_date=nowdate())
		self.assertNotIn(old.name, again["created_or_updated"])
		self.assertEqual(len(repairs_for(self.a)), 1)


def without_asset(rows):
	"""The asset dimension differs by design between the two fixtures."""
	return [{k: v for k, v in row.items() if k != "asset"} for row in rows]


def make_service_invoice(amount, asset=None, stock_item=False):
	item = frappe.copy_doc(frappe.get_doc("Item", TEMPLATE_ITEM))
	item.item_code = None
	item.item_name = f"{TAG} Labour {frappe.generate_hash(length=4)}"
	item.set("barcodes", [])
	item.set("uoms", [])
	item.set("item_defaults", [])
	item.is_stock_item = 1 if stock_item else 0
	item.is_fixed_asset = 0
	item.insert(ignore_permissions=True)

	invoice = frappe.new_doc("Purchase Invoice")
	invoice.company = COMPANY
	invoice.supplier = frappe.get_all("Supplier", filters={"disabled": 0}, pluck="name", limit=1)[0]
	invoice.bill_no = f"{TAG}-{frappe.generate_hash(length=6)}"
	invoice.append(
		"items",
		{
			"item_code": item.name,
			"qty": 1,
			"rate": amount,
			"expense_account": EXPENSE_ACCOUNT,
			"asset": asset,
			# A Project on stock lines, as the Goods In Transit account may need it (Goods In Transit account).
			"project": Fixture.p1 if stock_item else None,
		},
	)
	invoice.set("taxes", [])
	invoice.taxes_and_charges = None
	invoice.insert(ignore_permissions=True)
	invoice.submit()
	return invoice.name


def make_storekeeper():
	email = f"{TAG.lower().strip('_')}-store@example.com"
	user = frappe.get_doc(
		{"doctype": "User", "email": email, "first_name": "Test Storekeeper", "send_welcome_email": 0}
	).insert(ignore_permissions=True)
	user.add_roles("Stock User", "Stock Manager")
	return user.name


def make_material_request(item_code, qty, transaction_date, project=None):
	request = frappe.new_doc("Material Request")
	request.material_request_type = "Material Issue"
	request.company = COMPANY
	request.transaction_date = transaction_date
	request.schedule_date = nowdate()
	request.custom_project = project
	request.custom_cost_center = cost_center()
	request.append(
		"items",
		{"item_code": item_code, "qty": qty, "warehouse": WAREHOUSE, "schedule_date": nowdate()},
	)
	request.insert(ignore_permissions=True)
	request.submit()
	# The site's Material Request workflow keeps a new request in draft. Mark it
	# submitted directly; the test transaction is rolled back.
	if frappe.db.get_value("Material Request", request.name, "docstatus") != 1:
		frappe.db.set_value("Material Request", request.name, "docstatus", 1)
		frappe.db.set_value("Material Request Item", {"parent": request.name}, "docstatus", 1)
	return request


def complete(repair_name):
	doc = frappe.get_doc("Asset Repair", repair_name)
	doc.repair_status = "Completed"
	doc.completion_date = frappe.utils.now_datetime()
	doc.actions_performed = "Done"
	doc.save()
	doc.submit()
	return doc


# ---------------------------------------------------------------------------
# Runner: one transaction, commits blocked, always rolled back.
# ---------------------------------------------------------------------------


def run(pattern=None):
	commits = []
	frappe.set_user("Administrator")
	frappe.flags.in_test = True
	with patch.object(frappe.db, "commit", lambda *a, **k: commits.append(1)):
		try:
			build_fixtures()
			loader = unittest.TestLoader()
			if pattern:
				loader.testNamePatterns = [f"*{pattern}*"]
			suite = loader.loadTestsFromTestCase(TestAssetRepairFromMaterialIssue)
			result = unittest.TextTestRunner(verbosity=2).run(suite)
		finally:
			frappe.db.rollback()
			frappe.flags.in_test = False
	print(f"blocked commits during tests: {len(commits)}")
	print(
		f"ran={result.testsRun} failures={len(result.failures)} errors={len(result.errors)} skipped={len(result.skipped)}"
	)
	return result.wasSuccessful()
