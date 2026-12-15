"""Excel export: one workbook, one sheet per tab, built from the same data as the page.

Every sheet follows the filters and the permission scope on screen.
"""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from custom_addons.purchasing_kpi import evaluations, scope
from custom_addons.purchasing_kpi.attention import Attention
from custom_addons.purchasing_kpi.documents import Documents
from custom_addons.purchasing_kpi.evaluation_summary import EvaluationSummary
from custom_addons.purchasing_kpi.overview import Overview
from custom_addons.purchasing_kpi.sources import SOURCES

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
	return f"Purchasing_Staff_Performance_{f.from_date}_to_{f.to_date}.xlsx", out.getvalue()


class SheetWriter:
	def __init__(self, book, ctx, filters):
		self.book = book
		self.ctx = ctx
		self.filters = filters

	def write_all(self):
		self.summary()
		for source in SOURCES:
			self.documents(source)
		self.evaluations()
		self.attention()

	def summary(self):
		head = ["Buyer"]
		for s in SOURCES:
			head.append(s.title)
			if s.amount_label:
				head.append(f"{s.title} {s.amount_label}")
		head += ["Total Documents", "Total Drafts", "Cancelled", "No Project", "Avg Days to Submit", "Evaluation Score"]
		data = []
		for r in Overview(self.ctx).staff_rows():
			row = [r["full_name"]]
			for s in SOURCES:
				row.append(r["types"][s.key]["docs"] if s.attributed else None)
				if s.amount_label:
					row.append(r["types"][s.key]["amount"] if s.attributed else None)
			data.append([*row, r["total_docs"], r["total_drafts"], r["cancelled"], r["no_project"], r["avg_days"], r["eval_score"]])
		self._sheet("Summary", head, data)

	def documents(self, source):
		page = Documents(self.ctx, source).rows(limit=ROW_LIMIT)
		columns = source.list_columns()
		head = ["Document", "Date", *[c.label for c in columns]]
		data = [[r["name"], r["posting_date"], *[r.get(c.key) for c in columns]] for r in page["rows"]]
		self._sheet(source.title, head, data, self._cut_note(page))

	def evaluations(self):
		docs = evaluations.export_evaluations(self.ctx)
		questions = []
		for d in docs:
			questions.extend(r["question"] for r in d["ratings"] if r["question"] not in questions)
		head = ["ID", "Buyer", "From", "To", "Status", *questions, "Overall Score", "Remarks"]
		data = []
		for d in docs:
			given = {r["question"]: r["rating"] or None for r in d["ratings"]}
			data.append([
				d["name"], d["buyer_name"] or d["buyer"], d["from_date"], d["to_date"],
				"Submitted" if d["docstatus"] == 1 else "Draft", *[given.get(q) for q in questions],
				d["overall_score"], d["remarks"],
			])
		self._sheet("Evaluations", head, data)
		rows = EvaluationSummary(self.ctx).by_question()
		self._sheet("Question Averages", ["Question", "Average Rating"], [[r["question"], r["avg_rating"]] for r in rows])

	def attention(self):
		rows = Attention(self.ctx).all_rows(ROW_LIMIT + 1)  # one extra row tells us the list was cut
		note = None
		if len(rows) > ROW_LIMIT:
			rows = rows[:ROW_LIMIT]
			note = f"Showing the first {ROW_LIMIT} rows. Narrow the filters to see the rest."
		head = ["Issue", "Document Type", "Document", "Title", "Person", "Since", "Age (days)"]
		data = [[r["label"], r["doctype"], r["name"], r["title"], r["who"], r["since"], r["age_days"]] for r in rows]
		self._sheet("Needs Attention", head, data, note)

	def _cut_note(self, page):
		if page["total"] > ROW_LIMIT:
			return f"Showing the first {ROW_LIMIT} of {page['total']} rows. Narrow the filters to see the rest."

	def _sheet(self, title, head, data, note=None):
		ws = self.book.create_sheet(title[:31])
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
