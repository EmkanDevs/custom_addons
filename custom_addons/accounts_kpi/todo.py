"""What a person has to deal with, built from the Needs Attention queries.

- the To-Do panel: the oldest few documents of each kind, oldest first
- the nudge banner: how many drafts have waited too long, for a person looking at their own records
"""
from custom_addons.accounts_kpi.attention import PENDING_DAYS, Attention
from custom_addons.accounts_kpi.scope import full_names

TODO_ROWS = 5
KINDS = ("pending", "cancelled", "no_project")


def get_todo(ctx):
	attention = Attention(ctx)
	picked = ctx["filters"].get("accountant")
	return {
		"is_me": ctx["staff_only"],
		"name": full_names([picked]).get(picked) if picked else None,
		"days": PENDING_DAYS,
		"groups": {kind: attention.rows(kind, TODO_ROWS, 0) for kind in KINDS},
	}


def get_nudges(ctx):
	"""Only for the person's own records. A manager looking at the team gets no banner."""
	if not ctx["staff_only"]:
		return None
	# The draft query ignores the period, and no project is sent, so the banner does not change with the filters.
	oldest = Attention(ctx).rows("pending", 1, 0)
	return {"drafts": oldest["total"], "oldest_days": oldest["rows"][0]["age_days"] if oldest["rows"] else 0, "days": PENDING_DAYS}
