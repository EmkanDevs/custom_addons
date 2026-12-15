"""Roll-ups of submitted evaluations over any period: month, quarter, half year, year.

An evaluation counts when its dates overlap the chosen period. A person's
score is the plain average of their evaluation scores in that period.
SQL fragments are fixed strings. User input only travels as query parameters.
"""
import frappe

from custom_addons.accounts_kpi.scope import full_names, users_in_scope

IN_RANGE = "e.docstatus = 1 AND e.from_date <= %(to_date)s AND e.to_date >= %(from_date)s"


class EvaluationSummary:
	def __init__(self, ctx):
		self.users = users_in_scope(ctx)
		if ctx.get("staff_only"):  # an Accounts User sees only their own evaluation scores
			self.users = [u for u in self.users if u == frappe.session.user]
		self.params = {
			"from_date": ctx["filters"].from_date,
			"to_date": ctx["filters"].to_date,
			"users": tuple(self.users) or ("",),
		}

	def data(self):
		"""One row per person, and the team average for each question."""
		return {"users": self.by_user(), "questions": self.by_question()}

	def by_user(self):
		rows = frappe.db.sql(
			f"""
			SELECT e.accountant AS user, COUNT(*) AS evaluations,
				AVG(e.overall_score) AS avg_score, AVG(e.score_percent) AS avg_percent
			FROM `tabAccounts Staff Evaluation` e
			WHERE {IN_RANGE} AND e.accountant IN %(users)s
			GROUP BY e.accountant
			""",
			self.params,
			as_dict=True,
		)
		names = full_names({r["user"] for r in rows})
		for r in rows:
			r["full_name"] = names[r["user"]]
			r["evaluations"] = int(r["evaluations"])
			r["avg_score"] = round(float(r["avg_score"] or 0), 2)
			r["avg_percent"] = round(float(r["avg_percent"] or 0), 1)
		return sorted(rows, key=lambda r: r["full_name"].lower())

	def by_question(self):
		rows = frappe.db.sql(
			f"""
			SELECT r.question, AVG(CAST(r.rating AS DECIMAL(3, 1))) AS avg_rating, MIN(r.idx) AS position
			FROM `tabAccounts Staff Evaluation Rating` r
			INNER JOIN `tabAccounts Staff Evaluation` e
				ON e.name = r.parent AND r.parenttype = 'Accounts Staff Evaluation'
			WHERE {IN_RANGE} AND e.accountant IN %(users)s AND r.rating IN ('1', '2', '3', '4', '5')
			GROUP BY r.question
			ORDER BY position, r.question
			""",
			self.params,
			as_dict=True,
		)
		return [{"question": r["question"], "avg_rating": round(float(r["avg_rating"]), 2)} for r in rows]

	def scores_by_user(self):
		"""Map user id to their average score. Used by the dashboard table."""
		return {r["user"]: r["avg_score"] for r in self.by_user()}

	def history(self, per_user=12):
		"""Every submitted evaluation of each person in scope, oldest first. The period filter does not apply:
		a history is the point of looking back."""
		rows = frappe.db.sql(
			"""
			SELECT e.name, e.accountant AS user, e.from_date, e.to_date, e.overall_score
			FROM `tabAccounts Staff Evaluation` e
			WHERE e.docstatus = 1 AND e.accountant IN %(users)s
			ORDER BY e.to_date, e.from_date, e.name
			""",
			{"users": self.params["users"]},
			as_dict=True,
		)
		names = full_names({r["user"] for r in rows})
		people = {}
		for r in rows:
			person = people.setdefault(r["user"], {"user": r["user"], "full_name": names[r["user"]], "points": []})
			person["points"].append({
				"name": r["name"], "from_date": str(r["from_date"]), "to_date": str(r["to_date"]),
				"score": round(float(r["overall_score"] or 0), 2),
			})
		questions = self._question_history()
		for person in people.values():
			person["points"] = person["points"][-per_user:]
			person["questions"] = questions.get(person["user"], [])
		return sorted(people.values(), key=lambda p: p["full_name"].lower())

	def _question_history(self):
		"""Per person and question: the average of all their ratings, the latest and the one before."""
		rows = frappe.db.sql(
			"""
			SELECT e.accountant AS user, r.question, r.rating
			FROM `tabAccounts Staff Evaluation Rating` r
			INNER JOIN `tabAccounts Staff Evaluation` e
				ON e.name = r.parent AND r.parenttype = 'Accounts Staff Evaluation'
			WHERE e.docstatus = 1 AND e.accountant IN %(users)s AND r.rating IN ('1', '2', '3', '4', '5')
			ORDER BY e.to_date, e.from_date, e.name, r.idx
			""",
			{"users": self.params["users"]},
			as_dict=True,
		)
		ratings = {}
		for r in rows:
			ratings.setdefault(r["user"], {}).setdefault(r["question"], []).append(int(r["rating"]))
		return {
			user: [
				{
					"question": question,
					"average": round(sum(values) / len(values), 2),
					"latest": values[-1],
					"previous": values[-2] if len(values) > 1 else None,
				}
				for question, values in by_question.items()
			]
			for user, by_question in ratings.items()
		}
