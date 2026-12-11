"""Daily trend for the Dashboard line chart."""
from frappe.utils import add_days, date_diff

from custom_addons.it_kpi.inventory import Assets, Sims
from custom_addons.it_kpi.tasks import Tasks
from custom_addons.it_kpi.tickets import Tickets


class Trend:
	def __init__(self, ctx):
		self.ctx = ctx
		self.from_date = ctx["filters"].from_date
		self.to_date = ctx["filters"].to_date

	def data(self):
		"""One value per day for each series. Days with no activity are zero."""
		tickets = Tickets(self.ctx).daily()
		series = {
			"Tickets raised": tickets["raised"],
			"Tickets closed": tickets["closed"],
			"Tasks done": Tasks(self.ctx).done_daily(),
			"Assets added": Assets(self.ctx).added_daily(),
			"SIMs added": Sims(self.ctx).added_daily(),
		}
		days = self._days()
		return {
			"dates": days,
			"series": [{"name": name, "values": [counts.get(d, 0) for d in days]} for name, counts in series.items()],
		}

	def _days(self):
		count = date_diff(self.to_date, self.from_date) + 1
		return [str(add_days(self.from_date, i)) for i in range(count)]
