"""Spend analysis: where the money of the period went, from the submitted Purchase Orders.

Spend is the order total in the company currency (taxes included). Drafts and cancelled orders do not count.
The item group view uses line amounts, which leave taxes out, so its total differs a little from the order total.
"""
import frappe

from custom_addons.purchasing_kpi import projects, sources
from custom_addons.purchasing_kpi.scope import users_in_scope

TOP = 10
SOURCE = sources.BY_KEY["purchase_order"]


class Spend:
	def __init__(self, ctx):
		filters = ctx["filters"]
		self.params = {
			"from_date": filters.from_date,
			"to_date": filters.to_date,
			"users": tuple(users_in_scope(ctx)) or ("",),
		}
		self.project = filters.get("project")
		if self.project:
			self.params["project"] = self.project

	def data(self):
		cards = self._cards()
		total = cards["total"]
		suppliers = self._suppliers(total)
		return {
			"cards": {**cards, **self._concentration(suppliers)},
			"suppliers": suppliers,
			"projects": self._projects(total),
			"groups": self._groups(),
			"months": self._months(),
		}

	def _cards(self):
		row = frappe.db.sql(
			f"""
			SELECT COUNT(*) AS docs, COALESCE(SUM(x.amount), 0) AS total, COUNT(DISTINCT x.title) AS suppliers
			FROM ({SOURCE.base}) x WHERE {self._where()}
			""",
			self.params,
			as_dict=True,
		)[0]
		docs, total = int(row.docs or 0), float(row.total or 0)
		return {"docs": docs, "total": round(total, 2), "average": round(total / docs, 2) if docs else 0, "suppliers": int(row.suppliers or 0)}

	def _suppliers(self, total):
		rows = frappe.db.sql(
			f"""
			SELECT x.title AS label, COUNT(*) AS docs, SUM(x.amount) AS amount
			FROM ({SOURCE.base}) x WHERE {self._where()}
			GROUP BY x.title ORDER BY amount DESC, label LIMIT {TOP}
			""",
			self.params,
			as_dict=True,
		)
		return [_share(r, total) for r in rows]

	def _projects(self, total):
		only = "AND p.project = %(project)s" if self.project else ""
		rows = frappe.db.sql(
			f"""
			SELECT p.project AS label, COUNT(DISTINCT p.name) AS docs, SUM(p.amount) AS amount
			FROM ({SOURCE.project_rows}) p
			WHERE p.posting_date BETWEEN %(from_date)s AND %(to_date)s AND p.owner IN %(users)s AND p.docstatus = 1 {only}
			GROUP BY p.project ORDER BY amount DESC, label LIMIT {TOP}
			""",
			self.params,
			as_dict=True,
		)
		return projects.label_rows([_share(r, total) for r in rows])

	def _groups(self):
		rows = frappe.db.sql(
			f"""
			SELECT COALESCE(NULLIF(i.item_group, ''), 'Not set') AS label, COUNT(DISTINCT x.name) AS docs, SUM(i.base_amount) AS amount
			FROM ({SOURCE.base}) x INNER JOIN `tabPurchase Order Item` i ON i.parent = x.name
			WHERE {self._where()}
			GROUP BY label ORDER BY amount DESC, label
			""",
			self.params,
			as_dict=True,
		)
		total = sum(float(r.amount or 0) for r in rows)
		return [_share(r, total) for r in rows[:TOP]]

	def _months(self):
		rows = frappe.db.sql(
			f"""
			SELECT CONCAT(YEAR(x.posting_date), '-', LPAD(MONTH(x.posting_date), 2, '0')) AS label, COUNT(*) AS docs, SUM(x.amount) AS amount
			FROM ({SOURCE.base}) x WHERE {self._where()}
			GROUP BY label ORDER BY label
			""",
			self.params,
			as_dict=True,
		)
		return [{"label": r.label, "docs": int(r.docs), "amount": round(float(r.amount or 0), 2)} for r in rows]

	def _where(self):
		project = f"AND {SOURCE.match('project')}" if self.project else ""
		return (
			"x.docstatus = 1 AND x.posting_date BETWEEN %(from_date)s AND %(to_date)s "
			f"AND x.owner IN %(users)s {project}"
		)

	@staticmethod
	def _concentration(suppliers):
		"""How much of the spend the biggest suppliers hold, as a percent."""
		shares = [s["share"] for s in suppliers]
		return {"top_share": shares[0] if shares else 0, "top3_share": round(sum(shares[:3]), 1)}


def _share(row, total):
	amount = float(row.amount or 0)
	return {
		"label": row.label,
		"docs": int(row.docs or 0),
		"amount": round(amount, 2),
		"share": round(amount / total * 100, 1) if total else 0,
	}
