"""What a person has to deal with, built from the Needs Attention queries.

- the To-Do panel: three sections, the oldest few records of each, oldest first
- the nudge banner: how many tickets and tasks are late, for a person looking at their own records
"""
from custom_addons.it_kpi.attention import PENDING_DAYS, Attention
from custom_addons.it_kpi.scope import full_names

TODO_ROWS = 5
# Tickets and tasks are assigned to the person. SIM requests, SIMs and assets are the ones the person created.
GROUPS = {
	"tickets": ("aged_tickets", "reopened_tickets", "closed_no_date"),
	"tasks": ("overdue_tasks",),
	"stock": ("draft_sim_requests", "sims_no_holder", "assets_no_holder"),
}


def get_todo(ctx):
	attention = Attention(ctx)
	picked = ctx["filters"].get("it_user")
	return {
		"is_me": ctx["staff_only"],
		"name": full_names([picked]).get(picked) if picked else None,
		"days": PENDING_DAYS,
		"groups": {key: _group(attention, kinds) for key, kinds in GROUPS.items()},
	}


def _group(attention, kinds):
	"""The oldest rows across the kinds, and the full count. `kind` is what "Show all" opens."""
	parts = [attention.rows(kind, TODO_ROWS, 0) for kind in kinds]
	rows = sorted((r for part in parts for r in part["rows"]), key=lambda r: -r["age_days"])
	return {"total": sum(p["total"] for p in parts), "rows": rows[:TODO_ROWS], "kind": ",".join(kinds)}


def get_nudges(ctx):
	"""Only for the person's own records. A manager looking at the team gets no banner."""
	if not ctx["staff_only"]:
		return None
	attention = Attention(ctx)
	aged, overdue = attention.rows("aged_tickets", 1, 0), attention.rows("overdue_tasks", 1, 0)
	return {
		"aged": aged["total"], "overdue": overdue["total"], "days": PENDING_DAYS,
		"oldest_days": max([r["age_days"] for r in aged["rows"] + overdue["rows"]] or [0]),
	}
