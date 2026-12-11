"""CPC and non-CPC split for the IT Staff Performance page.

The data on each site decides what is non-CPC, so no company name is written here:
- Ticket: the branch of the Employee on the ticket. No branch means CPC.
- Task: the Branch field on the task. Empty means CPC.
- SIM: the "Not Under CPC" tick. The company is the Supplier, else "Other / not specified".
- IT Asset: always CPC, so the switch does not touch assets.
Each record type gives an SQL expression that holds the company name, or NULL for CPC.
SQL fragments are fixed strings. The picked company only travels as a query parameter.
"""
CPC = "CPC"
NON_CPC = "Non-CPC"
ALL = "All"
SCOPES = (CPC, NON_CPC, ALL)
OTHER = "Other / not specified"


def normalise(filters):
	"""Keep only a valid scope, All by default. A company only makes sense under Non-CPC."""
	scope = filters.get("company_scope")
	filters.company_scope = scope if scope in SCOPES else ALL
	company = str(filters.get("company") or "").strip()
	filters.company = company if company and filters.company_scope == NON_CPC else None


def params(filters):
	return {"company": filters.get("company")}


def condition(expr, filters):
	"""SQL that keeps the rows of the chosen scope. `expr` is the company expression of the rows."""
	scope = filters.get("company_scope") or ALL
	if scope == ALL:
		return "1 = 1"
	if scope == NON_CPC:
		return f"({expr} IS NOT NULL AND {expr} = %(company)s)" if filters.get("company") else f"{expr} IS NOT NULL"
	return f"{expr} IS NULL"


def names(ctx):
	"""Every Branch on this site, plus any company that has IT tickets, tasks or SIMs (for example a SIM supplier)."""
	import frappe

	from custom_addons.it_kpi.inventory import Sims
	from custom_addons.it_kpi.tasks import Tasks
	from custom_addons.it_kpi.tickets import Tickets

	found = set(frappe.get_all("Branch", pluck="name"))
	found |= set(Tickets(ctx).company_names()) | set(Tasks(ctx).company_names()) | set(Sims(ctx).company_names())
	return sorted(found, key=str.lower)


def breakdown(ctx):
	"""One row per company with its tickets, tasks and SIMs, for the By Company block."""
	from custom_addons.it_kpi.inventory import Sims
	from custom_addons.it_kpi.tasks import Tasks
	from custom_addons.it_kpi.tickets import Tickets

	merged = {}
	for key, source in (("tickets", Tickets(ctx)), ("tasks", Tasks(ctx)), ("sims", Sims(ctx))):
		for company, counts in source.by_company().items():
			merged.setdefault(company, {"company": company})[key] = counts
	rows = list(merged.values())
	for row in rows:
		row.setdefault("tickets", {"raised": 0, "closed": 0, "open_now": 0})
		row.setdefault("tasks", {"started": 0, "done": 0, "open_now": 0, "overdue": 0})
		row.setdefault("sims", {"total": 0, "added": 0, "in_use": 0})
	return sorted(rows, key=lambda r: r["company"].lower())
