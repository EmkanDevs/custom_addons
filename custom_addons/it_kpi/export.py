"""Excel export: one workbook, one sheet per tab, built from the same data as the page.

Every sheet follows the filters and the permission scope on screen. The list
sheets use the same period rules as the tabs: tickets raised, assets and SIMs
added, and tasks started in the period.
"""
from io import BytesIO

import frappe
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from custom_addons.it_kpi import company, evaluations, scope
from custom_addons.it_kpi.attention import Attention
from custom_addons.it_kpi.evaluation_summary import EvaluationSummary
from custom_addons.it_kpi.inventory import Assets, Sims
from custom_addons.it_kpi.overview import Overview
from custom_addons.it_kpi.tasks import Tasks
from custom_addons.it_kpi.tickets import Tickets

ROW_LIMIT = 50000


def build_export(filters):
	"""Return (file name, xlsx bytes)."""
	ctx = scope.resolve(filters)
	f = ctx["filters"]
	book = Workbook()
	book.remove(book.active)
	SheetWriter(book, ctx, filters).write_all()
	out = BytesIO()
	book.save(out)
	return f"IT_Staff_Performance_{f.from_date}_to_{f.to_date}.xlsx", out.getvalue()


class SheetWriter:
	def __init__(self, book, ctx, filters):
		self.book = book
		self.ctx = ctx
		self.filters = filters

	def write_all(self):
		self.summary()
		self.companies()
		self.tickets()
		self.inventory("IT Assets", Assets(self.ctx), "Asset Code", "Asset Name")
		self.inventory("SIMs", Sims(self.ctx), "Service No", "Package Plan")
		self.tasks()
		self.projects()
		self.evaluations()
		self.attention()

	def summary(self):
		head = ["IT User", "Tickets Assigned", "Tickets Closed", "Tickets Open", "Avg Days to Close",
			"Tasks Assigned", "Tasks Done", "Tasks Overdue", "Assets Added", "SIMs Added", "Evaluation Score"]
		keys = ["tickets_assigned", "tickets_closed", "tickets_open", "avg_days", "tasks_assigned",
			"tasks_done", "tasks_overdue", "assets_added", "sims_added", "eval_score"]
		staff = Overview(self.ctx).staff_rows()
		self._sheet("Summary", head, [[r["full_name"], *[r[k] for k in keys]] for r in staff])

	def companies(self):
		"""Non-CPC companies. Left out when the page shows CPC only."""
		if self.ctx["filters"].company_scope == company.CPC:
			return
		head = ["Company", "Tickets Raised", "Tickets Closed", "Tickets Open", "Tasks Started", "Tasks Done",
			"Tasks Open", "Tasks Overdue", "SIMs Total", "SIMs Added"]
		data = [
			[r["company"], r["tickets"]["raised"], r["tickets"]["closed"], r["tickets"]["open_now"],
				r["tasks"]["started"], r["tasks"]["done"], r["tasks"]["open_now"], r["tasks"]["overdue"],
				r["sims"]["total"], r["sims"]["added"]]
			for r in company.breakdown(self.ctx)
		]
		self._sheet("By Company", head, data)

	def tickets(self):
		page = Tickets(self.ctx).rows(scope="raised", limit=ROW_LIMIT)
		head = ["Ticket", "Company", "Raised On", "Requested By", "Service Group", "Service Type", "Status",
			"Assigned To", "Closed On", "Days to Close"]
		data = [
			[r["name"], r["company"] or company.CPC, _day(r["raised_on"]), r["requester"], r["service_group"], r["service_type"],
				r["status"], r["assignees"], _day(r["closed_on"]), r["days_to_close"]]
			for r in page["rows"]
		]
		self._sheet("Tickets", head, data, self._cut_note(page))

	def inventory(self, title, stats, label, detail):
		page = stats.rows(scope="added", limit=ROW_LIMIT)
		head = [label, "Company", "Type", detail, "Status", "Location", "Current Holder", "Added By", "Added On"]
		data = [
			[r["label"] or r["name"], r["company"] or company.CPC, r["type"], r["detail"], r["status"], r["location"], r["holder"],
				r["added_by_name"], _day(r["creation"])]
			for r in page["rows"]
		]
		self._sheet(title, head, data, self._cut_note(page))

	def tasks(self):
		page = Tasks(self.ctx).rows(kind="all", scope="started", limit=ROW_LIMIT)
		head = ["Task", "Company", "Project", "Assigned To", "Status", "Progress %", "Priority", "From", "To", "Done On", "Overdue"]
		data = [
			[r["subject"] or r["name"], r["company"] or company.CPC, r["project"] or "No project", r["assignees"], r["status"],
				r["progress"], r["priority"], _day(r["start_on"]), _day(r["exp_end_date"]), _day(r["done_on"]),
				"Yes" if r["overdue"] else "No"]
			for r in page["rows"]
		]
		self._sheet("Tasks", head, data, self._cut_note(page))

	def projects(self):
		page = Tasks(self.ctx).projects(limit=ROW_LIMIT)
		head = ["Project", "Status", "Progress %", "IT Tasks", "Tasks Done", "Starts", "Ends"]
		data = [
			[r["project_name"] or r["name"], r["status"], r["percent_complete"], r["tasks"], r["done"],
				_day(r["expected_start_date"]), _day(r["expected_end_date"])]
			for r in page["rows"]
		]
		self._sheet("IT Projects", head, data, self._cut_note(page))

	def evaluations(self):
		docs = [evaluations.get_evaluation(r.name) for r in evaluations.list_evaluations(self.filters)]
		questions = []
		for d in docs:
			questions.extend(r["question"] for r in d["ratings"] if r["question"] not in questions)
		head = ["ID", "IT User", "From", "To", "Status", *questions, "Overall Score", "Remarks"]
		data = []
		for d in docs:
			given = {r["question"]: r["rating"] or None for r in d["ratings"]}
			data.append([
				d["name"], d["it_user_name"] or d["it_user"], d["from_date"], d["to_date"],
				"Submitted" if d["docstatus"] == 1 else "Draft", *[given.get(q) for q in questions],
				d["overall_score"], d["remarks"],
			])
		self._sheet("Evaluations", head, data)
		self._question_averages()

	def attention(self):
		rows = Attention(self.ctx).all_rows(ROW_LIMIT)
		head = ["Issue", "Document Type", "Document", "Title", "Person", "Since", "Age (days)"]
		data = [[r["label"], r["doctype"], r["name"], r["title"], r["who"], r["since"], r["age_days"]] for r in rows]
		self._sheet("Needs Attention", head, data)

	def _question_averages(self):
		rows = EvaluationSummary(self.ctx).by_question()
		self._sheet("Question Averages", ["Question", "Average Rating"], [[r["question"], r["avg_rating"]] for r in rows])

	def _cut_note(self, page):
		if page["total"] > ROW_LIMIT:
			return f"Showing the first {ROW_LIMIT} of {page['total']} rows. Narrow the filters to see the rest."

	def _sheet(self, title, head, data, note=None):
		ws = self.book.create_sheet(title)
		if note:
			ws.append([note])
			ws["A1"].font = Font(bold=True, color="C00000")
		ws.append(head)
		header_row = ws.max_row
		for cell in ws[header_row]:
			cell.font = Font(bold=True, color="FFFFFF")
			cell.fill = PatternFill("solid", fgColor="1E293B")
			cell.alignment = Alignment(wrap_text=True, vertical="center")
		for row in data:
			ws.append(row)
		ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
		for i, h in enumerate(head, 1):
			longest = max([len(str(h))] + [len(str(r[i - 1])) for r in data[:200] if r[i - 1] is not None])
			ws.column_dimensions[get_column_letter(i)].width = min(max(longest + 2, 10), 50)


def _day(value):
	"""A date or datetime as YYYY-MM-DD, or None."""
	return str(value)[:10] if value else None
