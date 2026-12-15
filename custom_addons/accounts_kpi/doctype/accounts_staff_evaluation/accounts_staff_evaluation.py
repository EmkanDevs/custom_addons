import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from custom_addons.accounts_kpi.scope import team

RATINGS = ("1", "2", "3", "4", "5")
SETTINGS = "Accounts Staff Evaluation Settings"


class AccountsStaffEvaluation(Document):
	def before_insert(self):
		self.evaluated_by = frappe.session.user
		# The form may send one empty row, so check for questions, not for rows.
		if not any(r.question for r in self.ratings):
			self.populate_questions_snapshot()

	def validate(self):
		self.set_title()
		self.validate_dates()
		self.validate_accountant()
		self.validate_no_overlap()
		self.calculate_score()

	def on_submit(self):
		self.validate_ratings_on_submit()

	def populate_questions_snapshot(self):
		"""Copy the active questions from Settings, so later edits do not change old evaluations."""
		self.set("ratings", [])
		for question in active_questions():
			self.append("ratings", {"question": question, "rating": None, "remarks": ""})

	def set_title(self):
		self.title = f"{self.accountant_name or self.accountant}, {self.from_date} to {self.to_date}"

	def validate_dates(self):
		if not self.from_date or not self.to_date:
			frappe.throw(_("From Date and To Date are mandatory."))
		if getdate(self.from_date) > getdate(self.to_date):
			frappe.throw(_("From Date cannot be after To Date."))

	def validate_accountant(self):
		if self.accountant not in team():
			frappe.throw(_("{0} does not have an Accounts or Sales role (Accounts User, Accounts Manager, Sales User, Sales Manager).").format(frappe.bold(self.accountant)))

	def validate_no_overlap(self):
		"""One live evaluation per person for any stretch of days."""
		filters = {
			"docstatus": ["!=", 2],
			"accountant": self.accountant,
			"from_date": ["<=", self.to_date],
			"to_date": [">=", self.from_date],
		}
		ignored = [name for name in (self.name, self.amended_from) if name]
		if ignored:
			filters["name"] = ["not in", ignored]
		other = frappe.db.get_value(self.doctype, filters, ["name", "from_date", "to_date"], as_dict=True)
		if other:
			frappe.throw(
				_("Evaluation {0} already covers {1} to {2} for {3}, which overlaps this period.").format(
					frappe.bold(other.name), other.from_date, other.to_date, frappe.bold(self.accountant)
				)
			)

	def calculate_score(self):
		given = [flt(r.rating) for r in self.ratings if str(r.rating or "").strip() in RATINGS]
		self.overall_score = round(sum(given) / len(given), 2) if given else 0.0
		self.score_percent = round(self.overall_score / 5.0 * 100, 2)

	def validate_ratings_on_submit(self):
		if not self.ratings:
			frappe.throw(_("At least one question rating is required before submission."))
		for idx, row in enumerate(self.ratings, start=1):
			if str(row.rating or "").strip() not in RATINGS:
				frappe.throw(_("Row #{0}: Please rate '{1}' from 1 to 5 before submitting.").format(idx, row.question))


def active_questions():
	questions = frappe.get_single(SETTINGS).active_questions()
	if not questions:
		frappe.throw(_("No active questions. Add them in Accounts Staff Evaluation Settings first."))
	return questions


@frappe.whitelist()
def get_active_questions():
	"""Active questions for a new evaluation. A new form never runs the server onload, so the client asks."""
	return active_questions()
