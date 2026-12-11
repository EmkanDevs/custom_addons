"""Counts and lists for IT records that are stocked and handed out: assets and SIMs.

"Added" means created in the period by one of the users in scope. The user is
the record owner, since neither doctype has an "added by" field.
SQL fragments are fixed strings owned by the subclasses. User input only
travels as query parameters.
"""
import frappe

from custom_addons.it_kpi import company, search as text_search
from custom_addons.it_kpi.scope import full_names, users_in_scope

IN_PERIOD = "t.creation >= %(from_date)s AND t.creation < DATE_ADD(%(to_date)s, INTERVAL 1 DAY)"
NOT_SET = "Not set"


class Inventory:
	"""Base class. A subclass names the doctype and its columns."""

	doctype = ""
	holder_table = ""  # child table that lists who holds the record
	type_column = ""
	status_column = ""
	label_column = ""
	detail_column = ""
	company_expr = "NULL"  # SQL for the company of a record, NULL for CPC. Only SIMs are split.

	def __init__(self, ctx):
		self.users = users_in_scope(ctx)
		self.filters = ctx["filters"]
		self.params = {
			**company.params(ctx["filters"]),
			"from_date": ctx["filters"].from_date,
			"to_date": ctx["filters"].to_date,
			"users": tuple(self.users) or ("",),
		}
		# Project and Location narrow every query of this class, so cards, bars and lists agree.
		self.filter_sql = ""
		for field in ("project", "location"):
			if ctx["filters"].get(field):
				self.params[field] = ctx["filters"][field]
				self.filter_sql += f" AND t.{field} = %({field})s"
		# Project and Location only, for the By Company counts that must not follow the scope switch.
		self.base_filter_sql = self.filter_sql
		if self.company_expr != "NULL":
			self.filter_sql += f" AND {company.condition(self.company_expr, self.filters)}"

	def overview(self):
		"""Cards and one row per type. Totals are for all records, `added` is scoped."""
		types = self.by_type()
		cards = {
			"total": sum(r["total"] for r in types),
			"in_use": sum(r["in_use"] for r in types),
			"in_storage": sum(r["in_storage"] for r in types),
			"added": sum(r["added"] for r in types),
		}
		return {"cards": cards, "types": types}

	def by_type(self):
		rows = frappe.db.sql(
			f"""
			SELECT {self._type_expr()} AS type,
				COUNT(*) AS total,
				SUM(t.{self.status_column} = 'In Use') AS in_use,
				SUM(t.{self.status_column} = 'In Storage') AS in_storage,
				SUM({IN_PERIOD} AND t.owner IN %(users)s) AS added
			FROM `tab{self.doctype}` t
			WHERE 1 = 1{self.filter_sql}
			GROUP BY type
			ORDER BY total DESC
			""",
			self.params,
			as_dict=True,
		)
		for row in rows:
			for key in ("total", "in_use", "in_storage", "added"):
				row[key] = int(row[key] or 0)
			row["other"] = row["total"] - row["in_use"] - row["in_storage"]
		return rows

	def added_per_user(self):
		"""Map user id to the number of records added in the period."""
		rows = frappe.db.sql(
			f"""
			SELECT t.owner, COUNT(*)
			FROM `tab{self.doctype}` t
			WHERE {IN_PERIOD} AND t.owner IN %(users)s{self.filter_sql}
			GROUP BY t.owner
			""",
			self.params,
		)
		return {owner: count for owner, count in rows}

	def added_daily(self):
		"""Map date string to the number of records added that day."""
		rows = frappe.db.sql(
			f"""
			SELECT DATE(t.creation), COUNT(*)
			FROM `tab{self.doctype}` t
			WHERE {IN_PERIOD} AND t.owner IN %(users)s{self.filter_sql}
			GROUP BY DATE(t.creation)
			""",
			self.params,
		)
		return {str(day): count for day, count in rows}

	def places_by_user(self):
		"""Map user id to the locations of the records they added in the period."""
		rows = frappe.db.sql(
			f"""
			SELECT DISTINCT t.owner, t.location
			FROM `tab{self.doctype}` t
			WHERE {IN_PERIOD} AND t.owner IN %(users)s{self.filter_sql} AND t.location IS NOT NULL AND t.location != ''
			""",
			self.params,
		)
		return _group_by_first(rows)

	def rows(self, type=None, scope="added", limit=10, offset=0, status=None, search=None):
		"""One page of records. scope is "added" (period and users) or "all".
		status is "In Use", "In Storage" or "Other" (anything else). `search` narrows it by typed words."""
		where, params = self._row_filter(type, scope, status)
		where += " AND " + text_search.clause(search, self._search_columns(), params)
		total = frappe.db.sql(
			f"SELECT COUNT(*) FROM `tab{self.doctype}` t WHERE {where}", params
		)[0][0]
		rows = frappe.db.sql(
			f"""
			SELECT t.name, t.{self.label_column} AS label, {self._type_expr()} AS type,
				t.{self.detail_column} AS detail, t.{self.status_column} AS status,
				t.location, {self.company_expr} AS company, ({self._holder_sql()}) AS holder,
				t.owner AS added_by, t.creation
			FROM `tab{self.doctype}` t
			WHERE {where}
			ORDER BY t.creation DESC, t.name
			LIMIT %(offset)s, %(limit)s
			""",
			{**params, "limit": limit, "offset": offset},
			as_dict=True,
		)
		names = full_names({r["added_by"] for r in rows})
		for row in rows:
			row["added_by_name"] = names[row["added_by"]]
			row["creation"] = str(row["creation"])
		return {"total": total, "rows": rows}

	def _row_filter(self, type, scope, status):
		clauses, params = [f"1=1{self.filter_sql}"], dict(self.params)
		if scope == "added":
			clauses.append(f"{IN_PERIOD} AND t.owner IN %(users)s")
		if type:
			clauses.append(f"{self._type_expr()} = %(type)s")
			params["type"] = type
		if status == "Other":
			clauses.append(f"COALESCE(t.{self.status_column}, '') NOT IN ('In Use', 'In Storage')")
		elif status:
			clauses.append(f"t.{self.status_column} = %(status)s")
			params["status"] = status
		return " AND ".join(clauses), params

	# What a typed word is looked for in: the visible columns, the serial number, the holder and who added it.
	def _search_columns(self):
		return [
			"t.name LIKE @P@",
			f"t.{self.label_column} LIKE @P@",
			f"t.{self.detail_column} LIKE @P@",
			f"t.{self.status_column} LIKE @P@",
			f"{self._type_expr()} LIKE @P@",
			"t.serial_number LIKE @P@",
			"t.location LIKE @P@",
			f"{self.company_expr} LIKE @P@",
			f"""EXISTS (SELECT 1 FROM `tab{self.holder_table}` h WHERE h.parent = t.name
				AND h.parenttype = '{self.doctype}' AND h.to_date IS NULL AND h.name1 LIKE @P@)""",
			"EXISTS (SELECT 1 FROM `tabUser` u WHERE u.name = t.owner AND (u.full_name LIKE @P@ OR u.name LIKE @P@))",
		]

	def _type_expr(self):
		return f"COALESCE(NULLIF(t.{self.type_column}, ''), '{NOT_SET}')"

	# The current holder is the newest row with no end date.
	def _holder_sql(self):
		return f"""
			SELECT h.name1 FROM `tab{self.holder_table}` h
			WHERE h.parent = t.name AND h.parenttype = '{self.doctype}' AND h.to_date IS NULL
			ORDER BY h.idx DESC LIMIT 1
		"""


class Assets(Inventory):
	doctype = "IT Asset Management"
	holder_table = "IT Asset Assigned User2"
	type_column = "item_group"
	status_column = "current_status"
	label_column = "asset_local_code"
	detail_column = "item_name"


class Sims(Inventory):
	doctype = "SIM Management"
	holder_table = "SIM Assigned User"
	type_column = "sim_provider"
	status_column = "status"
	label_column = "service_no"
	detail_column = "package_plan_name"
	# Not Under CPC is ticked: the company is the supplier, or "Other" when none is filled in.
	company_expr = f"(CASE WHEN t.custom_not_under_cpc = 1 THEN COALESCE(NULLIF(t.custom_supplier_name, ''), NULLIF(t.custom_supplier, ''), '{company.OTHER}') END)"

	def by_company(self):
		"""Map company to its SIM counts. Ignores the scope switch, so every company stays visible."""
		rows = frappe.db.sql(
			f"""
			SELECT {self.company_expr} AS company, COUNT(*) AS total,
				SUM({IN_PERIOD} AND t.owner IN %(users)s) AS added,
				SUM(t.status = 'In Use') AS in_use
			FROM `tabSIM Management` t
			WHERE t.custom_not_under_cpc = 1{self.base_filter_sql}
			GROUP BY company
			""",
			self.params,
			as_dict=True,
		)
		return {r["company"]: {k: int(r[k] or 0) for k in ("total", "added", "in_use")} for r in rows}

	def company_names(self):
		return frappe.db.sql_list(
			f"SELECT DISTINCT {self.company_expr} FROM `tabSIM Management` t WHERE t.custom_not_under_cpc = 1"
		)


def _group_by_first(pairs):
	"""[(user, place), ...] to {user: sorted places}."""
	places = {}
	for user, place in pairs:
		places.setdefault(user, set()).add(place)
	return {user: sorted(values) for user, values in places.items()}
