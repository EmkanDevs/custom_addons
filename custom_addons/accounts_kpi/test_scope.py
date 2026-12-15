"""Tests for the Accountant filter: the team is every enabled user with an accounts or sales role."""
import frappe
from frappe.tests.utils import FrappeTestCase

from custom_addons.accounts_kpi import scope

PREFIX = "ackpi-test-"


def make_user(key, roles, enabled=1):
	email = f"{PREFIX}{key}@example.com"
	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True, ignore_permissions=True)
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": f"AcKpi {key.title()}",
			"enabled": enabled,
			"send_welcome_email": 0,
			"user_type": "System User",
			"roles": [{"role": r} for r in roles],
		}
	).insert(ignore_permissions=True)
	return user.name


def search(txt=""):
	rows = scope.get_team_users_query("User", txt, "name", 0, 1000, {})
	return [r[0] for r in rows]


class TestAccountantFilter(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.staff = make_user("staff", ["Accounts User"])
		cls.manager = make_user("manager", ["Accounts Manager"])
		cls.both = make_user("both", ["Accounts User", "Accounts Manager"])
		cls.sales = make_user("sales", ["Sales User"])
		cls.sales_manager = make_user("salesmgr", ["Sales Manager"])
		cls.other = make_user("other", ["Purchase User"])
		cls.disabled = make_user("disabled", ["Accounts User"], enabled=0)

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_team_has_both_roles(self):
		team = scope.team()
		self.assertIn(self.staff, team)
		self.assertIn(self.manager, team)
		self.assertIn(self.both, team)

	def test_team_has_sales_roles(self):
		team = scope.team()
		self.assertIn(self.sales, team)
		self.assertIn(self.sales_manager, team)

	def test_team_excludes_others(self):
		team = scope.team()
		self.assertNotIn(self.other, team)
		self.assertNotIn(self.disabled, team)
		self.assertNotIn("Administrator", team)
		self.assertNotIn("Guest", team)

	def test_team_has_no_duplicates(self):
		team = scope.team()
		self.assertEqual(len(team), len(set(team)))

	def test_team_matches_role_holders(self):
		expected = set(
			frappe.db.sql_list(
				"""SELECT DISTINCT hr.parent FROM `tabHas Role` hr JOIN `tabUser` u ON u.name = hr.parent
				WHERE u.enabled = 1 AND hr.parenttype = 'User'
					AND hr.role IN ('Accounts User', 'Accounts Manager', 'Sales User', 'Sales Manager')
					AND hr.parent NOT IN ('Administrator', 'Guest')"""
			)
		)
		self.assertEqual(set(scope.team()), expected)

	def test_link_query_matches_team(self):
		self.assertEqual(set(search()), set(scope.team()))

	def test_link_query_search_text(self):
		found = search("AcKpi Manager")
		self.assertIn(self.manager, found)
		self.assertNotIn(self.staff, found)
		self.assertNotIn(self.other, search(PREFIX))

	def test_manager_may_pick_any_team_user(self):
		frappe.set_user(self.manager)
		ctx = scope.resolve({"accountant": self.staff})
		self.assertTrue(ctx["is_manager"])
		self.assertEqual(scope.users_in_scope(ctx), [self.staff])

	def test_manager_may_not_pick_outsider(self):
		frappe.set_user(self.manager)
		with self.assertRaises(frappe.PermissionError):
			scope.resolve({"accountant": self.other})

	def test_staff_may_pick_any_team_user(self):
		frappe.set_user(self.staff)
		ctx = scope.resolve({"accountant": self.manager})
		self.assertTrue(ctx["staff_only"])
		self.assertEqual(scope.users_in_scope(ctx), [self.manager])

	def test_staff_without_pick_sees_whole_team(self):
		frappe.set_user(self.staff)
		ctx = scope.resolve({})
		self.assertEqual(set(scope.users_in_scope(ctx)), set(scope.team()))

	def test_staff_may_not_pick_outsider(self):
		frappe.set_user(self.staff)
		with self.assertRaises(frappe.PermissionError):
			scope.resolve({"accountant": self.other})

	def test_staff_evaluation_scores_only_own(self):
		from custom_addons.accounts_kpi.evaluation_summary import EvaluationSummary

		frappe.set_user(self.staff)
		self.assertEqual(EvaluationSummary(scope.resolve({"accountant": self.manager})).users, [])
		self.assertEqual(EvaluationSummary(scope.resolve({})).users, [self.staff])

	def test_staff_evaluation_list_only_own(self):
		from custom_addons.accounts_kpi import evaluations

		frappe.set_user(self.staff)
		self.assertEqual(evaluations.list_evaluations({"accountant": self.manager}), [])
		for row in evaluations.list_evaluations({}):
			self.assertEqual(row.accountant, self.staff)

	def test_manager_evaluation_scores_for_team(self):
		from custom_addons.accounts_kpi.evaluation_summary import EvaluationSummary

		frappe.set_user(self.manager)
		self.assertEqual(EvaluationSummary(scope.resolve({"accountant": self.staff})).users, [self.staff])

	def test_manager_viewing_as_staff_gets_staff_limits(self):
		from custom_addons.accounts_kpi.evaluation_summary import EvaluationSummary

		frappe.set_user(self.manager)
		ctx = scope.resolve({"accountant": self.staff, "view_as": "Accounts User"})
		self.assertTrue(ctx["staff_only"])
		self.assertEqual(EvaluationSummary(ctx).users, [])

	def test_todo_is_me_only_for_own_name(self):
		from custom_addons.accounts_kpi import todo

		frappe.set_user(self.staff)
		self.assertTrue(todo.get_todo(scope.resolve({"accountant": self.staff}))["is_me"])
		self.assertFalse(todo.get_todo(scope.resolve({"accountant": self.manager}))["is_me"])

	def test_nudge_is_about_own_drafts(self):
		from custom_addons.accounts_kpi import todo

		frappe.set_user(self.staff)
		self.assertIsNotNone(todo.get_nudges(scope.resolve({})))
		frappe.set_user(self.manager)
		self.assertIsNone(todo.get_nudges(scope.resolve({})))
