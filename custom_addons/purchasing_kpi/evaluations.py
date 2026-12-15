"""Evaluations tab backend. The rules live in the doctype controller; this only moves data."""
import frappe
from frappe import _
from frappe.utils import cint, get_first_day, get_last_day, nowdate

from custom_addons.purchasing_kpi import scope
from custom_addons.purchasing_kpi.doctype.purchasing_staff_evaluation.purchasing_staff_evaluation import (
	active_questions,
)
from custom_addons.purchasing_kpi.scope import MANAGER_ROLE

DOCTYPE = "Purchasing Staff Evaluation"
RATINGS = ("1", "2", "3", "4", "5")


def list_evaluations(filters=None, ctx=None, extra_fields=()):
	"""Evaluations in scope, newest first (capped). Pass `ctx` when the caller has already resolved the filters."""
	ctx = ctx or scope.resolve(filters)
	f = ctx["filters"]
	conds = {"docstatus": ["in", [0, 1]], "from_date": ["<=", f.to_date], "to_date": [">=", f.from_date]}
	if f.get("buyer"):
		conds["buyer"] = f.buyer
	own_only = ctx["staff_only"] or not ctx["can_evaluate"]
	if own_only:  # anyone who cannot evaluate sees only their own submitted evaluations
		conds.update(docstatus=1, buyer=frappe.session.user)
	return frappe.get_list(  # non-evaluators have no doctype access; own_only above limits the rows
		DOCTYPE,
		ignore_permissions=own_only,
		filters=conds,
		fields=["name", "buyer", "buyer_name", "from_date", "to_date", "docstatus", "overall_score", *extra_fields],
		order_by="from_date desc, creation desc",
		limit_page_length=200,
	)


def export_evaluations(ctx):
	"""The evaluations in scope with their ratings, for the Excel export.

	Reads the ratings of every listed evaluation in one query, instead of loading each evaluation.
	The list already applies the same access rules as `get_evaluation`.
	"""
	rows = list_evaluations(ctx=ctx, extra_fields=["overall_remarks"])
	ratings = {}
	if rows:
		for r in frappe.get_all(
			f"{DOCTYPE} Rating",
			filters={"parenttype": DOCTYPE, "parentfield": "ratings", "parent": ["in", [row.name for row in rows]]},
			fields=["parent", "question", "rating"],
			order_by="parent asc, idx asc",
		):
			ratings.setdefault(r.parent, []).append({"question": r.question, "rating": cint(r.rating)})
	for row in rows:
		row.update(
			from_date=str(row.from_date),
			to_date=str(row.to_date),
			remarks=row.pop("overall_remarks"),
			ratings=ratings.get(row.name, []),
		)
	return rows


def get_evaluation(name):
	doc = frappe.get_doc(DOCTYPE, name)
	_check_readable(doc)
	evaluator = frappe.db.get_value("User", doc.evaluated_by, "full_name") if doc.evaluated_by else None
	ratings = [{"question": r.question, "rating": cint(r.rating), "remarks": r.remarks} for r in doc.ratings]
	return {
		"name": doc.name,
		"buyer": doc.buyer,
		"buyer_name": doc.buyer_name,
		"from_date": str(doc.from_date),
		"to_date": str(doc.to_date),
		"docstatus": doc.docstatus,
		"overall_score": doc.overall_score,
		"score_percent": doc.score_percent,
		"complete": bool(ratings) and all(r["rating"] for r in ratings),
		"remarks": doc.overall_remarks,
		"evaluated_by": evaluator or doc.evaluated_by,
		"ratings": ratings,
		"can_edit": doc.docstatus == 0 and doc.has_permission("write"),
	}


def get_form_data():
	"""Questions and default dates for the New Evaluation dialog."""
	require_evaluator()
	today = nowdate()
	return {
		"questions": active_questions(),
		"from_date": str(get_first_day(today)),
		"to_date": str(get_last_day(today)),
	}


def save_evaluation(data, submit=0):
	require_evaluator()
	data = frappe.parse_json(data)
	doc = _load_or_new(data)
	_apply(doc, data)
	if cint(submit):
		_check_complete(doc)
	doc.insert() if doc.is_new() else doc.save()
	if cint(submit):
		doc.submit()
	return doc.name


def _load_or_new(data):
	if data.get("name"):
		doc = frappe.get_doc(DOCTYPE, data["name"])
		if doc.docstatus != 0:
			frappe.throw(_("Only draft evaluations can be edited here."))
		return doc
	doc = frappe.new_doc(DOCTYPE)
	doc.populate_questions_snapshot()
	return doc


def _apply(doc, data):
	for field in ("buyer", "from_date", "to_date", "overall_remarks"):
		doc.set(field, data.get(field))
	by_question = {r.get("question"): r for r in data.get("ratings") or []}
	for row in doc.ratings:
		given = by_question.get(row.question) or {}
		rating = str(given.get("rating") or "")
		if rating and rating not in RATINGS:
			frappe.throw(_("Rating must be between 1 and 5."))
		row.rating = rating or None
		row.remarks = given.get("remarks") or ""


def _check_readable(doc):
	"""Managers use doctype permissions. A staff user may read only their own submitted evaluation."""
	if {MANAGER_ROLE, "System Manager"} & set(frappe.get_roles()):
		doc.check_permission("read")
	elif not (doc.docstatus == 1 and doc.buyer == frappe.session.user):
		frappe.throw(_("Not permitted."), frappe.PermissionError)


def _check_complete(doc):
	for row in doc.ratings:
		if row.rating not in RATINGS:
			frappe.throw(_("Please rate '{0}' before submitting.").format(row.question))


def require_evaluator():
	if not {MANAGER_ROLE, "System Manager"} & set(frappe.get_roles()):
		frappe.throw(_("Only procurement managers can evaluate."), frappe.PermissionError)
