"""Things that need attention: work that is waiting, and records that look wrong.

Two groups, both shown as counts and as lists of records:
- pending: unassigned and aged tickets, overdue tasks, SIM requests not yet approved.
- accuracy: reopened and cancelled requests, closed tickets with missing data,
  assets and SIMs in use with no holder.
Pending items are a snapshot of now. Reopened and cancelled use the chosen
period. The other accuracy items look at all records.
SQL fragments are fixed strings. User input only travels as query parameters.
"""
import frappe
from frappe import _

from custom_addons.it_kpi import company, search as text_search
from custom_addons.it_kpi.inventory import Sims
from custom_addons.it_kpi.scope import full_names
from custom_addons.it_kpi.tasks import BASE as TASK_BASE
from custom_addons.it_kpi.tasks import IS_OVERDUE, Tasks
from custom_addons.it_kpi.tickets import BASE as TICKET_BASE
from custom_addons.it_kpi.tickets import IS_OPEN, RAISED_IN, Tickets

PENDING_DAYS = 3  # an open ticket older than this is "aged"
MAX_PAGE_SIZE = 100

# Every query returns the same five columns, so they can be joined.
NONE = "SELECT NULL AS doctype, NULL AS name, NULL AS title, NULL AS who, NULL AS since FROM DUAL WHERE 1 = 0"
CREATED_IN = "t.creation >= %(from_date)s AND t.creation < DATE_ADD(%(to_date)s, INTERVAL 1 DAY)"
NO_TICKET_TODO = """NOT EXISTS (SELECT 1 FROM `tabToDo` a WHERE a.reference_type = 'Helpdesk Request'
	AND a.reference_name = x.name AND a.status != 'Cancelled')"""
TICKET_WHO = """(SELECT GROUP_CONCAT(td.allocated_to) FROM `tabToDo` td
	WHERE td.reference_type = 'Helpdesk Request' AND td.reference_name = x.name AND td.status != 'Cancelled')"""
TASK_WHO = """(SELECT GROUP_CONCAT(td.allocated_to) FROM `tabToDo` td
	WHERE td.reference_type = 'Task' AND td.reference_name = x.name AND td.status != 'Cancelled')"""

# kind, group, title, sub title, colour, name of the method that builds its query
KINDS = [
	("unassigned_tickets", "pending", "Unassigned Tickets", "Open, nobody assigned", "red", "_unassigned_tickets"),
	("aged_tickets", "pending", "Aged Tickets", f"Open for over {PENDING_DAYS} days", "amber", "_aged_tickets"),
	("overdue_tasks", "pending", "Overdue Tasks", "Open and past the end date", "red", "_overdue_tasks"),
	("draft_sim_requests", "pending", "SIM Requests Waiting", "Draft, not yet approved", "amber", "_draft_sim_requests"),
	("reopened_tickets", "accuracy", "Reopened Tickets", "Raised in the period, then reopened", "amber", "_reopened_tickets"),
	("cancelled_requests", "accuracy", "Cancelled Requests", "Created in the period", "red", "_cancelled_requests"),
	("closed_no_date", "accuracy", "Closed Without Date", "Closed tickets missing the close date", "amber", "_closed_no_date"),
	("closed_unassigned", "accuracy", "Closed, Nobody Assigned", "Closed tickets with no assignee", "amber", "_closed_unassigned"),
	("assets_no_holder", "accuracy", "Assets Without Holder", "In use, no current holder", "purple", "_assets_no_holder"),
	("sims_no_holder", "accuracy", "SIMs Without Holder", "In use, no current holder", "purple", "_sims_no_holder"),
]
GROUPS = ("pending", "accuracy")
# What a typed word is looked for in. @P@ is where the word goes. The person column holds user ids, so names are matched too.
SEARCH_COLUMNS = [
	"u.name LIKE @P@", "u.title LIKE @P@", "u.doctype LIKE @P@", "u.who LIKE @P@",
	"EXISTS (SELECT 1 FROM `tabUser` uu WHERE FIND_IN_SET(uu.name, u.who) AND uu.full_name LIKE @P@)",
]
BY_KIND = {k[0]: k for k in KINDS}


class Attention:
	def __init__(self, ctx):
		self.tickets = Tickets(ctx)
		self.tasks = Tasks(ctx)
		self.picked = bool(ctx["filters"].get("it_user"))
		self.params = {**self.tasks.params, **self.tickets.params, "days": PENDING_DAYS}
		# SIM requests, assets and SIMs have no assignee. For one person they mean the ones that person created.
		if self.picked:
			self.params["owner"] = ctx["filters"].it_user
		self.location = ctx["filters"].get("location")
		if self.location:
			self.params["location"] = self.location

	def data(self):
		"""Counts for both groups."""
		return {group: self._tiles(group) for group in GROUPS}

	def rows(self, kind, limit=10, offset=0, search=None):
		"""One page of records. kind is one kind, or a whole group. `search` narrows it by typed words."""
		union = self._union(self._kinds_for(kind))
		params = dict(self.params)
		where = text_search.clause(search, SEARCH_COLUMNS, params)
		total = frappe.db.sql(f"SELECT COUNT(*) FROM ({union}) u WHERE {where}", params)[0][0]
		rows = frappe.db.sql(
			f"""
			SELECT u.kind, u.doctype, u.name, u.title, u.who, u.since,
				DATEDIFF(CURDATE(), DATE(u.since)) AS age_days
			FROM ({union}) u
			WHERE {where}
			ORDER BY u.since, u.name
			LIMIT %(offset)s, %(limit)s
			""",
			{**params, "limit": min(max(int(limit), 1), MAX_PAGE_SIZE), "offset": max(int(offset), 0)},
			as_dict=True,
		)
		self._tidy(rows)
		return {"total": total, "rows": rows}

	def all_rows(self, limit):
		"""Every kind in one list. Used by the Excel export."""
		union = self._union(list(BY_KIND))
		rows = frappe.db.sql(
			f"""
			SELECT u.kind, u.doctype, u.name, u.title, u.who, u.since,
				DATEDIFF(CURDATE(), DATE(u.since)) AS age_days
			FROM ({union}) u ORDER BY u.kind, u.since, u.name LIMIT %(limit)s
			""",
			{**self.params, "limit": limit},
			as_dict=True,
		)
		self._tidy(rows)
		return rows

	def _tiles(self, group):
		return [
			{"kind": kind, "title": title, "sub": sub, "colour": colour, "count": self._count(kind)}
			for kind, g, title, sub, colour, _builder in KINDS
			if g == group
		]

	def _count(self, kind):
		return frappe.db.sql(f"SELECT COUNT(*) FROM ({self._sql(kind)}) q", self.params)[0][0]

	def _kinds_for(self, kind):
		if kind in GROUPS:
			return [k[0] for k in KINDS if k[1] == kind]
		if "," in kind:  # several kinds in one list, as the To-Do panel's "Show all" asks
			wanted = kind.split(",")
			if all(k in BY_KIND for k in wanted):
				return wanted
		if kind in BY_KIND:
			return [kind]
		frappe.throw(_("Unknown kind."))

	def _union(self, kinds):
		parts = [
			f"SELECT '{kind}' AS kind, q.doctype, q.name, q.title, q.who, q.since FROM ({self._sql(kind)}) q"
			for kind in kinds
		]
		return " UNION ALL ".join(parts)

	def _sql(self, kind):
		return getattr(self, BY_KIND[kind][5])()

	def _tidy(self, rows):
		people = {u for r in rows for u in (r["who"] or "").split(",") if u}
		names = full_names(people)
		for r in rows:
			users = [u for u in (r["who"] or "").split(",") if u]
			r["who"] = ", ".join(names[u] for u in users)
			r["label"] = BY_KIND[r["kind"]][2]
			r["since"] = str(r["since"])[:10] if r["since"] else None
			r["age_days"] = int(r["age_days"] or 0)

	# Project and Location narrow the records that have those fields. Others ignore a location.
	def _project_sql(self, alias):
		return f" AND {alias}.project = %(project)s" if "project" in self.params else ""

	def _owner_sql(self, alias):
		return f" AND {alias}.owner = %(owner)s" if self.picked else ""

	def _location_sql(self):
		return " AND t.location = %(location)s" if self.location else ""

	# ---- pending

	def _unassigned_tickets(self):
		return f"""
			SELECT 'Helpdesk Request' AS doctype, x.name, x.service_type AS title,
				x.requester AS who, x.raised_on AS since
			FROM ({TICKET_BASE}) x
			WHERE {IS_OPEN} AND {NO_TICKET_TODO} AND {self.tickets.scope_sql()}
		"""

	def _aged_tickets(self):
		return f"""
			SELECT 'Helpdesk Request' AS doctype, x.name, x.service_type AS title,
				{TICKET_WHO} AS who, x.raised_on AS since
			FROM ({TICKET_BASE}) x
			WHERE {IS_OPEN} AND x.raised_on < DATE_SUB(NOW(), INTERVAL %(days)s DAY)
				AND {self.tickets.scope_sql()}
		"""

	def _overdue_tasks(self):
		return f"""
			SELECT 'Task' AS doctype, x.name, x.subject AS title, {TASK_WHO} AS who,
				x.exp_end_date AS since
			FROM ({TASK_BASE}) x
			WHERE {IS_OVERDUE} AND {self.tasks.scope_sql()}
		"""

	def _draft_sim_requests(self):
		return f"""
			SELECT 'Request New SIM' AS doctype, r.name,
				CONCAT_WS(' - ', NULLIF(r.full_name, ''), NULLIF(r.reason_of_purchase, '')) AS title,
				r.owner AS who, r.creation AS since
			FROM `tabRequest New SIM` r
			WHERE r.docstatus = 0{self._project_sql("r")}{self._owner_sql("r")}
		"""

	# ---- accuracy

	def _reopened_tickets(self):
		return f"""
			SELECT 'Helpdesk Request' AS doctype, x.name, x.service_type AS title,
				{TICKET_WHO} AS who, x.raised_on AS since
			FROM ({TICKET_BASE}) x
			WHERE {RAISED_IN} AND {self.tickets.scope_sql()} AND EXISTS (
				SELECT 1 FROM `tabState Change Items` c
				INNER JOIN `tabState Change Items` n ON n.parent = c.parent
					AND n.parenttype = c.parenttype AND n.modification_time > c.modification_time
					AND n.workflow_state != 'Closed'
				WHERE c.parent = x.name AND c.parenttype = 'Helpdesk Request' AND c.workflow_state = 'Closed')
		"""

	def _cancelled_requests(self):
		if self.picked:
			return NONE
		return f"""
			SELECT 'Helpdesk Request' AS doctype, t.name, sg.name AS title, t.owner AS who, t.creation AS since
			FROM `tabHelpdesk Request` t
			INNER JOIN `tabService Group` sg ON sg.name = t.custom_service_group
				AND sg.department IN %(departments)s
			WHERE t.docstatus = 2 AND {CREATED_IN}{self._project_sql("t")}
			UNION ALL
			SELECT 'Request New SIM' AS doctype, t.name,
				CONCAT_WS(' - ', NULLIF(t.full_name, ''), NULLIF(t.reason_of_purchase, '')) AS title,
				t.owner AS who, t.creation AS since
			FROM `tabRequest New SIM` t
			WHERE t.docstatus = 2 AND {CREATED_IN}{self._project_sql("t")}
		"""

	def _closed_no_date(self):
		return f"""
			SELECT 'Helpdesk Request' AS doctype, x.name, x.service_type AS title,
				{TICKET_WHO} AS who, x.closed_on AS since
			FROM ({TICKET_BASE}) x
			WHERE x.workflow_state = 'Closed' AND x.stored_closed_on IS NULL AND {self.tickets.scope_sql()}
		"""

	def _closed_unassigned(self):
		return f"""
			SELECT 'Helpdesk Request' AS doctype, x.name, x.service_type AS title,
				x.requester AS who, x.closed_on AS since
			FROM ({TICKET_BASE}) x
			WHERE x.workflow_state = 'Closed' AND {NO_TICKET_TODO} AND {self.tickets.scope_sql()}
		"""

	def _assets_no_holder(self):
		return self._no_holder(
			"IT Asset Management", "IT Asset Assigned User2", "current_status",
			"CONCAT_WS(' - ', NULLIF(t.asset_local_code, ''), NULLIF(t.item_name, ''))",
		)

	def _sims_no_holder(self):
		return self._no_holder(
			"SIM Management", "SIM Assigned User", "status",
			"CONCAT_WS(' - ', NULLIF(t.service_no, ''), NULLIF(t.sim_provider, ''))",
			company.condition(Sims.company_expr, self.tickets.filters),
		)

	def _no_holder(self, doctype, holder_table, status_column, title_sql, scope_sql="1 = 1"):
		return f"""
			SELECT '{doctype}' AS doctype, t.name, {title_sql} AS title, t.owner AS who, t.creation AS since
			FROM `tab{doctype}` t
			WHERE t.{status_column} = 'In Use'{self._project_sql("t")}{self._location_sql()}{self._owner_sql("t")} AND {scope_sql} AND NOT EXISTS (
				SELECT 1 FROM `tab{holder_table}` h
				WHERE h.parent = t.name AND h.parenttype = '{doctype}' AND h.to_date IS NULL)
		"""
