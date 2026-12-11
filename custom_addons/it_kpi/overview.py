"""Dashboard cards and trend, and the one-row-per-IT-user table of the Performance Report tab."""
import frappe

from custom_addons.it_kpi.evaluation_summary import EvaluationSummary
from custom_addons.it_kpi.inventory import Assets, Sims
from custom_addons.it_kpi.scope import full_names, it_team, users_in_scope
from custom_addons.it_kpi.tasks import Tasks
from custom_addons.it_kpi.tickets import Tickets
from custom_addons.it_kpi.trend import Trend

MIN_TEAM_FOR_AVERAGE = 3  # with fewer people an average would point at one colleague
AVERAGE_KEYS = ("tickets_assigned", "tickets_closed", "tickets_open", "tasks_assigned", "tasks_done", "tasks_overdue",
	"assets_added", "sims_added")


def team_average(ctx):
	"""The average per team member for the same period and filters, so a person can see where they stand.

	Only the average leaves this function, never a colleague's row. It is hidden for a team that is too small.
	"""
	members = it_team()
	if len(members) < MIN_TEAM_FOR_AVERAGE:
		return {"available": False, "size": len(members)}
	filters = frappe._dict(ctx["filters"])
	filters.it_user = None
	rows = Overview({**ctx, "filters": filters, "allowed_users": members}).staff_rows()
	days = [r["avg_days"] for r in rows if r["avg_days"] is not None]
	return {
		"available": True,
		"size": len(members),
		**{key: round(sum(r[key] for r in rows) / len(members), 1) for key in AVERAGE_KEYS},
		"avg_days": round(sum(days) / len(days), 1) if days else None,
	}


class Overview:
	def __init__(self, ctx):
		self.ctx = ctx
		self.users = users_in_scope(ctx)

	def data(self):
		assets, sims = Assets(self.ctx), Sims(self.ctx)
		tickets, tasks = Tickets(self.ctx), Tasks(self.ctx)
		asset_stats, sim_stats, ticket_stats = assets.overview(), sims.overview(), tickets.overview()
		task_stats = tasks.overview()
		return {
			"cards": {
				"tickets_raised": ticket_stats["cards"]["raised"],
				"tickets_closed": ticket_stats["cards"]["closed"],
				"tasks_started": task_stats["cards"]["started"],
				"tasks_done": task_stats["cards"]["done"],
				"assets_added": asset_stats["cards"]["added"],
				"sims_added": sim_stats["cards"]["added"],
				"assets_total": asset_stats["cards"]["total"],
				"sims_total": sim_stats["cards"]["total"],
			},
			"trend": Trend(self.ctx).data(),
			"company_scope": self.ctx["filters"].company_scope,
			"company": self.ctx["filters"].company,
		}

	def staff_rows(self):
		"""One row per IT user. The Performance Report tab, the report and the export share this."""
		assets, sims = Assets(self.ctx), Sims(self.ctx)
		tickets, tasks = Tickets(self.ctx), Tasks(self.ctx)
		return self._staff(
			assets.added_per_user(), sims.added_per_user(), tickets.per_user(), tasks.per_user(),
			EvaluationSummary(self.ctx).scores_by_user(), self._places(assets, sims, tasks),
		)

	def _staff(self, assets_added, sims_added, ticket_stats, task_stats, scores, places):
		names = full_names(self.users)
		rows = [
			{
				"user": user,
				"full_name": names[user],
				"assets_added": assets_added.get(user, 0),
				"sims_added": sims_added.get(user, 0),
				**self._ticket_columns(ticket_stats.get(user, {})),
				**self._task_columns(task_stats.get(user, {})),
				"eval_score": scores.get(user),
				"places": places.get(user, []),
			}
			for user in self.users
		]
		return sorted(rows, key=lambda r: r["full_name"].lower())

	@staticmethod
	def _ticket_columns(stats):
		return {
			"tickets_assigned": stats.get("assigned", 0),
			"tickets_closed": stats.get("closed", 0),
			"tickets_open": stats.get("open_now", 0),
			"avg_days": stats.get("avg_days"),
		}

	@staticmethod
	def _task_columns(stats):
		return {
			"tasks_assigned": stats.get("assigned", 0),
			"tasks_done": stats.get("done", 0),
			"tasks_open": stats.get("open_now", 0),
			"tasks_overdue": stats.get("overdue", 0),
		}

	@staticmethod
	def _places(assets, sims, tasks):
		"""Locations of what each person added, then the projects they worked on."""
		merged = {}
		for source in (assets.places_by_user(), sims.places_by_user(), tasks.places_by_user()):
			for user, values in source.items():
				merged.setdefault(user, [])
				merged[user].extend(v for v in values if v not in merged[user])
		return merged
