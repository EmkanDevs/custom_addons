from frappe.model.document import Document


class ITStaffEvaluationSettings(Document):
	def active_questions(self):
		return [q.question for q in self.questions if q.is_active]
