"""Dashboard cards and trend, and the one-row-per-buyer table of the Performance Report tab."""
import frappe
from frappe.utils import add_days, date_diff

from custom_addons.purchasing_kpi.attention import Attention
from custom_addons.purchasing_kpi.documents import Documents, average_days
from custom_addons.purchasing_kpi.evaluation_summary import EvaluationSummary
from custom_addons.purchasing_kpi.scope import full_names, team, users_in_scope
from custom_addons.purchasing_kpi.sources import SOURCES


# A team average of fewer people would let a person work out a colleague's number from it.
MIN_TEAM_FOR_AVERAGE = 3


def team_average(ctx):
	"""The average per team member for the same period and project, so a person can see where they stand.

	Only the average leaves this function, never a colleague's row. It is hidden for a team that is too small.
	"""
	members = team()
	if len(members) < MIN_TEAM_FOR_AVERAGE:
		return {"available": False, "size": len(members)}
	filters = frappe._dict(ctx["filters"])
	filters.buyer = None
	rows = Overview({**ctx, "filters": filters, "allowed_users": members}).staff_rows()

	def mean(values):
		return round(sum(values) / len(members), 1)

	return {
		"available": True,
		"size": len(members),
		"types": {key: {"docs": mean([r["types"][key]["docs"] for r in rows]), "amount": mean([r["types"][key]["amount"] for r in rows]),
			"qty": mean([r["types"][key]["qty"] for r in rows])} for key in rows[0]["types"]},
		"total_docs": mean([r["total_docs"] for r in rows]),
		"total_drafts": mean([r["total_drafts"] for r in rows]),
		"cancelled": mean([r["cancelled"] for r in rows]),
		"no_project": mean([r["no_project"] for r in rows]),
	}


class Overview:
	def __init__(self, ctx):
		self.ctx = ctx
		self.users = users_in_scope(ctx)
		self.documents = {s.key: Documents(ctx, s) for s in SOURCES}

	def data(self):
		previous = self._previous_ctx()
		before = {s.key: Documents(previous, s).cards() for s in SOURCES}
		return {
			"types": [self._type(s, before[s.key]) for s in SOURCES],
			"trend": self._trend(),
			"previous": {"from_date": previous["filters"].from_date, "to_date": previous["filters"].to_date},
		}

	def staff_rows(self):
		"""One row per buyer. The Performance Report tab and the export share this."""
		per_user = {key: docs.per_user() for key, docs in self.documents.items()}
		names = full_names(self.users)
		scores = EvaluationSummary(self.ctx).scores_by_user()
		issues = Attention(self.ctx).per_user()
		rows = [self._staff_row(user, names[user], per_user, scores.get(user), issues.get(user, {})) for user in self.users]
		return sorted(rows, key=lambda r: r["full_name"].lower())

	def _type(self, source, before):
		cards = self.documents[source.key].cards()
		return {
			"key": source.key, "docs": cards["docs"], "drafts": cards["drafts"], "amount": cards["amount"], "qty": cards["qty"],
			"avg_days": cards["avg_days"], "prev_docs": before["docs"], "prev_amount": before["amount"],
		}

	def _previous_ctx(self):
		"""The same number of days straight before the chosen period. The arrows on the cards compare with it."""
		filters = frappe._dict(self.ctx["filters"])
		span = date_diff(filters.to_date, filters.from_date) + 1
		filters.to_date = str(add_days(filters.from_date, -1))
		filters.from_date = str(add_days(filters.to_date, -(span - 1)))
		return {**self.ctx, "filters": filters}

	@staticmethod
	def _staff_row(user, full_name, per_user, eval_score, issues):
		empty = {"docs": 0, "drafts": 0, "amount": 0, "qty": 0, "submitted": 0, "turn_seconds": 0}
		counts = {key: users.get(user, empty) for key, users in per_user.items()}
		submitted = sum(c["submitted"] for c in counts.values())
		return {
			"user": user,
			"full_name": full_name,
			"eval_score": eval_score,
			"types": counts,
			"total_docs": sum(c["docs"] for c in counts.values()),
			"total_drafts": sum(c["drafts"] for c in counts.values()),
			"cancelled": issues.get("cancelled", 0),
			"no_project": issues.get("no_project", 0),
			"avg_days": average_days(sum(c["turn_seconds"] for c in counts.values()), submitted),
		}

	def _trend(self):
		"""One value per day for each document type, as counts and as amounts. Quiet days are zero."""
		days = self._days()
		daily = {s.key: self.documents[s.key].daily() for s in SOURCES}

		def series(index):
			return [
				{"name": s.title, "values": [daily[s.key].get(d, [0, 0])[index] for d in days]} for s in SOURCES
			]

		return {"dates": days, "documents": series(0), "amount": series(1)}

	def _days(self):
		filters = self.ctx["filters"]
		count = date_diff(filters.to_date, filters.from_date) + 1
		return [str(add_days(filters.from_date, i)) for i in range(count)]
