import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from custom_addons.it_kpi.scope import it_team

RATINGS = ("1", "2", "3", "4", "5")


class ITStaffEvaluation(Document):
	def before_insert(self):
		self.evaluated_by = frappe.session.user
		# The form may send one empty row, so check for questions, not for rows.
		if not any(r.question for r in self.ratings):
			self.populate_questions_snapshot()

	def validate(self):
		self.set_title()
		self.validate_dates()
		self.validate_it_user()
		self.validate_no_overlap()
		self.calculate_score()

	def on_submit(self):
		self.validate_ratings_on_submit()

	def populate_questions_snapshot(self):
		"""Copy the active questions from Settings, so later edits do not change old evaluations."""
		questions = frappe.get_single("IT Staff Evaluation Settings").active_questions()
		if not questions:
			frappe.throw(_("No active questions. Add them in IT Staff Evaluation Settings first."))
		self.set("ratings", [])
		for question in questions:
			self.append("ratings", {"question": question, "rating": None, "remarks": ""})

	def set_title(self):
		self.title = f"{self.it_user_name or self.it_user}, {self.from_date} to {self.to_date}"

	def validate_dates(self):
		if not self.from_date or not self.to_date:
			frappe.throw(_("From Date and To Date are mandatory."))
		if getdate(self.from_date) > getdate(self.to_date):
			frappe.throw(_("From Date cannot be after To Date."))

	def validate_it_user(self):
		if self.it_user not in it_team():
			frappe.throw(_("{0} is not an active IT department user.").format(frappe.bold(self.it_user)))

	def validate_no_overlap(self):
		"""One live evaluation per person for any stretch of days."""
		filters = {
			"docstatus": ["!=", 2],
			"it_user": self.it_user,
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
					frappe.bold(other.name), other.from_date, other.to_date, frappe.bold(self.it_user)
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
				frappe.throw(
					_("Row #{0}: Please rate '{1}' from 1 to 5 before submitting.").format(idx, row.question)
				)


@frappe.whitelist()
def get_active_questions():
	"""Active questions for a new evaluation. A new form never runs the server onload, so the client asks."""
	questions = frappe.get_single("IT Staff Evaluation Settings").active_questions()
	if not questions:
		frappe.throw(_("No active questions. Add them in IT Staff Evaluation Settings first."))
	return questions
