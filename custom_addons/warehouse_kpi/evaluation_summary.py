"""Roll-ups of submitted Warehouse Staff Evaluations: score by storekeeper, average by question, score history.

An evaluation counts in a period when its dates overlap it. A person's score is the plain average of their
evaluation scores in that period. SQL fragments are fixed strings. User input only travels as query parameters.
"""
import frappe

IN_RANGE = "e.docstatus = 1 AND e.from_date <= %(to_date)s AND e.to_date >= %(from_date)s"


class EvaluationSummary:
	def __init__(self, ctx):
		f = ctx["filters"]
		storekeeper = f.get("storekeeper")
		users = [storekeeper] if storekeeper else list(ctx["allowed_users"])
		self.params = {"from_date": f.from_date, "to_date": f.to_date, "users": tuple(users) or ("",)}
		self.warehouse_sql = self._warehouse_sql(f.get("warehouse"), ctx["allowed_warehouses"])

	def _warehouse_sql(self, warehouse, allowed):
		"""One chosen warehouse, or the warehouses this manager may see. Empty means no restriction."""
		if warehouse:
			self.params["warehouse"] = warehouse
			return " AND e.warehouse = %(warehouse)s"
		if allowed:
			self.params["allowed_warehouses"] = tuple(allowed)
			return " AND e.warehouse IN %(allowed_warehouses)s"
		return ""

	def data(self, limit=10, offset=0):
		"""One page of storekeepers, the count of all of them, and the team average for each question."""
		users = self.by_user()
		return {
			"users": users[offset : offset + limit],
			"total": len(users),
			"questions": self.by_question(),
		}

	def by_user(self):
		rows = frappe.db.sql(
			f"""
			SELECT e.storekeeper AS user, COUNT(*) AS evaluations,
				AVG(e.overall_score) AS avg_score, AVG(e.score_percent) AS avg_percent
			FROM `tabWarehouse Staff Evaluation` e
			WHERE {IN_RANGE} AND e.storekeeper IN %(users)s {self.warehouse_sql}
			GROUP BY e.storekeeper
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
			FROM `tabWarehouse Staff Evaluation Rating` r
			INNER JOIN `tabWarehouse Staff Evaluation` e
				ON e.name = r.parent AND r.parenttype = 'Warehouse Staff Evaluation'
			WHERE {IN_RANGE} AND e.storekeeper IN %(users)s {self.warehouse_sql}
				AND r.rating IN ('1', '2', '3', '4', '5')
			GROUP BY r.question
			ORDER BY position, r.question
			""",
			self.params,
			as_dict=True,
		)
		return [{"question": r["question"], "avg_rating": round(float(r["avg_rating"]), 2)} for r in rows]

	def history(self, limit=10, offset=0, per_user=12):
		"""One page of storekeepers with their submitted evaluations, oldest first. The period filter does not
		apply: a history is the point of looking back. Only the people on the page are read in full."""
		people = self._people_with_evaluations()
		page = people[offset : offset + limit]
		params = {k: v for k, v in self.params.items() if k not in ("from_date", "to_date")}
		params["users"] = tuple(p["user"] for p in page) or ("",)
		rows = frappe.db.sql(
			f"""
			SELECT e.name, e.storekeeper AS user, e.from_date, e.to_date, e.overall_score
			FROM `tabWarehouse Staff Evaluation` e
			WHERE e.docstatus = 1 AND e.storekeeper IN %(users)s {self.warehouse_sql}
			ORDER BY e.to_date, e.from_date, e.name
			""",
			params,
			as_dict=True,
		)
		by_user = {p["user"]: {**p, "points": []} for p in page}
		for r in rows:
			by_user[r["user"]]["points"].append({
				"name": r["name"], "from_date": str(r["from_date"]), "to_date": str(r["to_date"]),
				"score": round(float(r["overall_score"] or 0), 2),
			})
		questions = self._question_history(params)
		for person in by_user.values():
			person["points"] = person["points"][-per_user:]
			person["questions"] = questions.get(person["user"], [])
		return {"total": len(people), "rows": [by_user[p["user"]] for p in page]}

	def _people_with_evaluations(self):
		"""Every storekeeper in scope who has a submitted evaluation, by name."""
		params = {k: v for k, v in self.params.items() if k not in ("from_date", "to_date")}
		users = frappe.db.sql_list(
			f"""
			SELECT DISTINCT e.storekeeper FROM `tabWarehouse Staff Evaluation` e
			WHERE e.docstatus = 1 AND e.storekeeper IN %(users)s {self.warehouse_sql}
			""",
			params,
		)
		names = full_names(set(users))
		people = [{"user": u, "full_name": names[u]} for u in users]
		return sorted(people, key=lambda p: p["full_name"].lower())

	def _question_history(self, params):
		"""Per person and question: the average of all their ratings, the latest and the one before."""
		rows = frappe.db.sql(
			f"""
			SELECT e.storekeeper AS user, r.question, r.rating
			FROM `tabWarehouse Staff Evaluation Rating` r
			INNER JOIN `tabWarehouse Staff Evaluation` e
				ON e.name = r.parent AND r.parenttype = 'Warehouse Staff Evaluation'
			WHERE e.docstatus = 1 AND e.storekeeper IN %(users)s {self.warehouse_sql}
				AND r.rating IN ('1', '2', '3', '4', '5')
			ORDER BY e.to_date, e.from_date, e.name, r.idx
			""",
			params,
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


def full_names(users):
	"""Map user id to full name. A user without a full name shows the id."""
	if not users:
		return {}
	rows = frappe.get_all("User", filters={"name": ["in", list(users)]}, fields=["name", "full_name"])
	names = {r["name"]: r["full_name"] or r["name"] for r in rows}
	return {u: names.get(u, u) for u in users}
