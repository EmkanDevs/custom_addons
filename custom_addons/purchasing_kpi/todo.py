"""What a person has to deal with, built from the Needs Attention queries.

- the To-Do panel: the oldest few documents of each kind, oldest first
- the nudge banner: how many of a buyer's own items have waited too long, for a person looking at their own records
"""
from custom_addons.purchasing_kpi.attention import PENDING_DAYS, Attention
from custom_addons.purchasing_kpi.scope import full_names

TODO_ROWS = 5
# "waiting" stands for the old drafts of every type, late purchase orders and unacknowledged PO invoices. "fixes" stands for cancelled,
# no project and incomplete suppliers. mr_no_po is team work: it shows for any buyer.
KINDS = ("mr_no_po", "waiting", "fixes")
NUDGE_KINDS = ("drafts", "unacknowledged")


def get_todo(ctx):
	attention = Attention(ctx)
	picked = ctx["filters"].get("buyer")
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
	# These queries ignore the period, and no project is sent, so the banner does not change with the filters.
	attention = Attention(ctx)
	pages = [attention.rows(kind, 1, 0) for kind in NUDGE_KINDS]
	return {
		"drafts": sum(p["total"] for p in pages),
		"oldest_days": max((p["rows"][0]["age_days"] for p in pages if p["rows"]), default=0),
		"days": PENDING_DAYS,
	}
