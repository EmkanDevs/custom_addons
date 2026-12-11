"""Whitelisted methods for the Accounts Staff Performance page."""
import erpnext
import frappe
from frappe import _
from frappe.utils import cint

from custom_addons.accounts_kpi import evaluations, export, scope, sources, summary, todo
from custom_addons.accounts_kpi.attention import Attention
from custom_addons.accounts_kpi.documents import Documents
from custom_addons.accounts_kpi.evaluation_summary import EvaluationSummary
from custom_addons.accounts_kpi.overview import Overview, team_average
from custom_addons.accounts_kpi.scope import MANAGER_ROLE, STAFF_ROLE

ALLOWED_ROLES = (STAFF_ROLE, MANAGER_ROLE, "System Manager")
MAX_PAGE_SIZE = 100


@frappe.whitelist()
def get_page_context():
	"""Role flags for the UI."""
	_check_access()
	is_manager = scope.resolve()["is_manager"]
	return {
		"is_staff_only": not is_manager,
		"can_evaluate": is_manager,
		"currency": erpnext.get_default_currency(),
		"sources": [
			{k: getattr(s, k) for k in ("key", "doctype", "title", "by_label", "amount_label", "colour")}
			for s in sources.SOURCES
		],
	}


@frappe.whitelist()
def get_dashboard(filters=None):
	return Overview(_resolve(filters)).data()


@frappe.whitelist()
def get_staff(filters=None):
	return Overview(_resolve(filters)).staff_rows()


@frappe.whitelist()
def get_team_average(filters=None):
	"""Average per team member, for the comparison on a person's page. Never a colleague's own numbers."""
	return team_average(_resolve(filters))


@frappe.whitelist()
def get_documents(filters=None, kind=None):
	"""Cards and the By and By Project tables of one document type."""
	return Documents(_resolve(filters), sources.get(kind)).overview()


@frappe.whitelist()
def get_document_rows(filters=None, kind=None, status="all", by=None, proj=None, limit=10, offset=0, search=None):
	status = status if status in ("submitted", "draft") else "all"
	return Documents(_resolve(filters), sources.get(kind)).rows(
		status, by or None, proj or None, _limit(limit), _offset(offset), search
	)


@frappe.whitelist()
def get_evaluations(filters=None):
	_check_access()
	return evaluations.list_evaluations(filters)


@frappe.whitelist()
def get_evaluation(name):
	_check_access()
	return evaluations.get_evaluation(name)


@frappe.whitelist()
def get_evaluation_form():
	_check_access()
	return evaluations.get_form_data()


@frappe.whitelist(methods=["POST"])
def save_evaluation(data, submit=0):
	_check_access()
	return evaluations.save_evaluation(data, submit)


@frappe.whitelist()
def get_evaluation_facts(accountant, from_date, to_date):
	"""The numbers of one accountant for a period, shown beside the ratings in the evaluation dialog."""
	_check_access()
	evaluations.require_evaluator()
	ctx = scope.resolve({"accountant": accountant, "from_date": from_date, "to_date": to_date})
	rows = Overview(ctx).staff_rows()
	return rows[0] if rows else None


@frappe.whitelist()
def get_evaluation_summary(filters=None):
	return EvaluationSummary(_resolve(filters)).data()


@frappe.whitelist()
def get_evaluation_history(filters=None):
	return EvaluationSummary(_resolve(filters)).history()


@frappe.whitelist()
def get_attention(filters=None):
	return Attention(_resolve(filters)).data()


@frappe.whitelist()
def get_attention_rows(filters=None, kind="pending", limit=10, offset=0, search=None):
	return Attention(_resolve(filters)).rows(kind, _limit(limit), _offset(offset), search)


@frappe.whitelist()
def get_todo(filters=None):
	"""The oldest documents a person has to deal with: old drafts, cancelled ones, ones with no project."""
	ctx = _resolve(filters)
	return todo.get_todo(ctx)


@frappe.whitelist()
def get_nudges(view_as=None):
	"""A short warning for a person looking at their own records. None for anyone else."""
	ctx = _resolve({"view_as": view_as})
	return todo.get_nudges(ctx)


@frappe.whitelist()
def get_document_summary(doctype, name):
	_check_access()
	return summary.get_summary(doctype, name)


@frappe.whitelist()
def export_excel(filters=None):
	"""Download the workbook for the same filters and scope as the screen."""
	_check_access()
	filename, content = export.build_export(filters)
	frappe.response["filename"] = filename
	frappe.response["filecontent"] = content
	frappe.response["type"] = "binary"


def _resolve(filters):
	_check_access()
	return scope.resolve(filters)


def _check_access():
	if not set(frappe.get_roles()) & set(ALLOWED_ROLES):
		frappe.throw(_("You are not permitted to view this page."), frappe.PermissionError)


def _limit(value):
	return min(max(cint(value), 1), MAX_PAGE_SIZE)


def _offset(value):
	return max(cint(value), 0)
