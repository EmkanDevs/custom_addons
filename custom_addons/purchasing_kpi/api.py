"""Whitelisted methods for the Purchasing Staff Performance page."""
import erpnext
import frappe
from frappe import _
from frappe.utils import cint

from custom_addons import kpi_export
from custom_addons.purchasing_kpi import evaluations, scope, sources, summary, todo
from custom_addons.purchasing_kpi.attention import Attention
from custom_addons.purchasing_kpi.documents import Documents
from custom_addons.purchasing_kpi.evaluation_summary import EvaluationSummary
from custom_addons.purchasing_kpi.overview import Overview, team_average
from custom_addons.purchasing_kpi.pipeline import Pipeline
from custom_addons.purchasing_kpi.spend import Spend
from custom_addons.purchasing_kpi.scope import MANAGER_ROLE, STAFF_ROLE

# Every allowed role sees the team and may pick any Buyer, but only MANAGER_ROLE may evaluate (see scope.py).
ALLOWED_ROLES = (STAFF_ROLE, "Purchase Manager", MANAGER_ROLE, "System Manager")
MAX_PAGE_SIZE = 100


@frappe.whitelist()
def get_page_context():
	"""Role flags for the UI."""
	_check_access()
	ctx = scope.resolve()
	return {
		"is_staff_only": not ctx["is_manager"],
		"can_evaluate": ctx["can_evaluate"],
		"currency": erpnext.get_default_currency(),
		"sources": [s.as_context() for s in sources.SOURCES],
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
	"""Cards, the By tables and the By Project table of one document type."""
	return Documents(_resolve(filters), sources.get(kind)).overview()


@frappe.whitelist()
def get_document_rows(filters=None, kind=None, status="all", by_key=None, by_value=None, proj=None, limit=10, offset=0, search=None):
	status = status if status in ("submitted", "draft") else "all"
	return Documents(_resolve(filters), sources.get(kind)).rows(
		status, by_key or None, by_value, proj or None, _limit(limit), _offset(offset), search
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
def get_evaluation_facts(buyer, from_date, to_date):
	"""The numbers of one buyer for a period, shown beside the ratings in the evaluation dialog."""
	_check_access()
	evaluations.require_evaluator()
	ctx = scope.resolve({"buyer": buyer, "from_date": from_date, "to_date": to_date})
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
def get_pipeline(filters=None):
	"""Where the period's purchase requests are, from request to order, and how long each step took."""
	return Pipeline(_resolve(filters)).data()


@frappe.whitelist()
def get_pipeline_rows(filters=None, stage="open", limit=10, offset=0, search=None):
	return Pipeline(_resolve(filters)).rows(stage, _limit(limit), _offset(offset), search)


@frappe.whitelist()
def get_spend(filters=None):
	"""Where the money of the period went: by supplier, project, item group and month."""
	return Spend(_resolve(filters)).data()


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


@frappe.whitelist(methods=["POST"])
def export_excel(filters=None):
	"""Queue the workbook for the same filters and scope as the screen. The page downloads it when ready."""
	_check_access()
	scope.resolve(filters)  # report bad filters or scope now, not from the background job
	return kpi_export.start("purchasing", "custom_addons.purchasing_kpi.export.build_export", filters)


# Read-only methods the page may ask for together. Anything else must be called on its own.
BATCHABLE = (
	"get_dashboard", "get_staff", "get_team_average", "get_documents", "get_document_rows", "get_attention",
	"get_attention_rows", "get_pipeline", "get_pipeline_rows", "get_spend", "get_todo",
)


@frappe.whitelist()
def get_batch(calls):
	"""Run several of the read-only methods above in one request. `calls` is a list of [method, args].

	One request instead of many saves the fixed cost of each. A failure in one call is returned for that
	call only, so the others still show."""
	results = []
	for method, args in frappe.parse_json(calls):
		if method not in BATCHABLE:
			results.append({"error": _("Method {0} cannot be batched.").format(method)})
			continue
		try:
			results.append({"data": globals()[method](**(args or {}))})
		except Exception as e:
			results.append({"error": str(e), "type": e.__class__.__name__})
	return results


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
