// Dashboard tab: summary cards, a daily trend, and the records behind them.
// The records of tickets, assets, SIMs and tasks sit under one switch, so there is one tab, not four.

const IT_TREND_COLOURS = ["#2563eb", "#16a34a", "#7c3aed", "#d97706", "#0d9488"];
// How Daily Activity can be shown. Totals views ignore the grouping.
const IT_CHART_TYPES = [["line", "Line"], ["area", "Area"], ["bar", "Bars"], ["stacked", "Stacked bars"], ["donut", "Donut (totals)"], ["table", "Table"]];
const IT_CHART_GROUPS = [["day", "By day"], ["week", "By week"], ["month", "By month"]];
const IT_DETAILS = [["tickets", "Tickets"], ["assets", "IT Assets"], ["sims", "SIM Management"], ["tasks", "Projects & Tasks"]];

class ItDashboard {
	// personal() tells if the page shows one person. on_drill opens a list on another tab.
	constructor({ parent, fetch, call, on_pick_company, personal, on_drill, fetch_team }) {
		this.personal = personal;
		this.fetch_team = fetch_team; // () -> Promise<team average>, asked for when one person is shown
		this.on_pick_company = on_pick_company; // (company name) -> narrows the whole page to that company
		this.fetch = fetch; // () -> Promise<dashboard data>
		this.call = call; // (method, args) -> Promise, used by the record views
		this.detail = "tickets";
		this.detail_opts = {};
		this.chart = { type: this.saved("type", "line"), group: this.saved("group", "day") };
		const switch_html = IT_DETAILS.map(([key, label]) =>
			`<a class="it-detail-btn btn btn-sm btn-default" data-detail="${key}">${__(label)}</a>`).join(" ");
		const panes = IT_DETAILS.map(([key]) => `<div class="it-detail-pane" data-detail="${key}" style="display:none"></div>`).join("");
		this.$root = $(`
			<div>
				<div class="it-todo-slot"></div>
				<div class="kpi-cards it-summary"></div>
				<div class="kpi-box it-companies-box" style="display:none">
					<div class="kpi-box-title"><span>${__("By Company")}</span><span class="text-muted it-companies-note"></span></div>
					<div class="kpi-scroll it-companies"></div>
				</div>
				<div class="kpi-grid-2">
					<div class="kpi-box"><div class="kpi-box-title">${__("Activity by Type")}</div><div class="it-type-bars"></div></div>
					<div class="kpi-box it-chart-box">
						<div class="kpi-box-title"><span>${__("Daily Activity")}</span><span class="it-chart-controls">${this.chart_controls()}</span></div>
						<div class="it-trend"></div>
					</div>
				</div>
				<div class="kpi-box it-detail-head">
					<div class="kpi-box-title"><span>${__("Records")}</span><span class="it-detail-switch">${switch_html}</span></div>
				</div>
				${panes}
			</div>`).appendTo(parent);
		this.todo = new ItTodo({ parent: this.$root.find(".it-todo-slot"), call, personal, on_drill });
		this.build_views();
		this.$root.on("change", ".it-chart-type", (e) => this.set_chart("type", e.target.value));
		this.$root.on("change", ".it-chart-group", (e) => this.set_chart("group", e.target.value));
		this.$root.on("click", ".it-summary [data-drill], .it-type-bars [data-drill]", (e) => this.open_card(ItUi.read_drill(e.currentTarget)));
		this.$root.on("click", ".it-company-pick", (e) => this.on_pick_company($(e.currentTarget).data("company")));
		this.$root.on("click", ".it-detail-btn", (e) => this.show_detail($(e.currentTarget).data("detail"), {}));
	}

	build_views() {
		const pane = (key) => this.$root.find(`.it-detail-pane[data-detail=${key}]`);
		const call = this.call;
		this.views = {
			tickets: new ItTicketsView({ parent: pane("tickets"), call }),
			assets: new ItInventoryView({
				parent: pane("assets"), call,
				config: { noun: "Assets", accent: "amber", doctype: "IT Asset Management", type_title: "Assets by Type", overview_api: "get_assets", rows_api: "get_asset_rows" },
			}),
			sims: new ItInventoryView({
				parent: pane("sims"), call,
				config: { noun: "SIMs", split_by_company: true, accent: "teal", doctype: "SIM Management", type_title: "SIMs by Provider", overview_api: "get_sims", rows_api: "get_sim_rows" },
			}),
			tasks: new ItTasksView({ parent: pane("tasks"), call }),
		};
	}

	// opts.detail picks the records to show, the rest goes to that view. It comes from a click on another tab.
	reset(opts = {}) {
		const { detail, ...rest } = opts;
		if (detail) this.detail = detail;
		this.detail_opts = detail ? rest : {};
		this.load();
	}

	load() {
		const token = (this.token = (this.token || 0) + 1);
		this.todo.load();
		// On one person's page, the team average is fetched with the cards so they appear together.
		const team = this.personal() ? this.fetch_team() : Promise.resolve(null);
		Promise.all([this.fetch(), team]).then(([data, avg]) => {
			if (token !== this.token) return;
			this.render(data, avg && avg.available ? avg : null);
			this.load_companies(data, token);
		});
		this.show_detail(this.detail, this.detail_opts);
		this.detail_opts = {};
	}

	// The By Company table only shows when the page includes non-CPC work. It lists every non-CPC company, with the picked one marked.
	load_companies({ company_scope, company }, token) {
		const $box = this.$root.find(".it-companies-box");
		$box.toggle(company_scope !== "CPC");
		if (company_scope === "CPC") return;
		this.call("get_companies").then((rows) => {
			if (token === this.token) this.render_companies(rows, company);
		});
	}

	render_companies(rows, picked) {
		const e = ItUi.esc;
		const num = (v) => `<td class="num">${v ? v : `<span class="text-muted">0</span>`}</td>`;
		const head = [["Company"], ["Tickets Raised", true], ["Tickets Closed", true], ["Tickets Open", true],
			["Tasks Started", true], ["Tasks Done", true], ["Tasks Open", true], ["SIMs", true]];
		const body = rows.map((r) => `
			<tr class="${r.company === picked ? "it-active" : ""}">
				<td><a class="it-company-pick" data-company="${e(r.company)}"><b>${e(r.company)}</b></a></td>
				${num(r.tickets.raised)}${num(r.tickets.closed)}${num(r.tickets.open_now)}
				${num(r.tasks.started)}${num(r.tasks.done)}${num(r.tasks.open_now)}${num(r.sims.total)}
			</tr>`);
		this.$root.find(".it-companies-note").text(__("Click a company to see only its work. IT Assets are CPC only."));
		this.$root.find(".it-companies").html(rows.length
			? ItUi.table(head, body)
			: ItUi.empty("No non-CPC work found", "No ticket, task or SIM belongs to another company yet.", ""));
	}

	// A card shows its records below and scrolls to them.
	open_card({ tab, scope }) {
		this.show_detail(tab, { scope }, true);
	}

	show_detail(key, opts, scroll = false) {
		this.detail = key;
		this.$root.find(".it-detail-btn").each((_, el) => {
			const active = $(el).data("detail") === key;
			$(el).toggleClass("btn-primary", active).toggleClass("btn-default", !active);
		});
		this.$root.find(".it-detail-pane").each((_, el) => $(el).toggle($(el).data("detail") === key));
		this.views[key].reset(opts);
		if (scroll) this.$root.find(".it-detail-head")[0].scrollIntoView({ behavior: "smooth", block: "start" });
	}

	render(data, team = null) {
		this.render_cards(data.cards, team);
		this.render_type_bars(data.cards);
		this.render_trend(data.trend);
	}

	// Like "Transactions by Type" on the warehouse page: one bar per kind of IT work, biggest first, click to see the records.
	render_type_bars(c) {
		// The colours match the cards and the chart, so one kind of work has one colour everywhere.
		const kinds = [
			["Tickets Raised", c.tickets_raised, { tab: "tickets", scope: "raised" }, "blue"],
			["Tickets Closed", c.tickets_closed, { tab: "tickets", scope: "closed" }, "green"],
			["Tasks Started", c.tasks_started, { tab: "tasks", scope: "started" }, "purple"],
			["Tasks Done", c.tasks_done, { tab: "tasks", scope: "done" }, "purple"],
			["Assets Added", c.assets_added, { tab: "assets", scope: "added" }, "amber"],
			["SIMs Added", c.sims_added, { tab: "sims", scope: "added" }, "teal"],
		// Assets are CPC only, so their bar is left out when the page includes other companies.
		].filter(([label]) => label !== "Assets Added" || ItFilters.company_scope === "CPC").sort((a, b) => b[1] - a[1]);
		const drills = Object.fromEntries(kinds.map(([label, , drill]) => [label, drill]));
		const html = kinds.some((k) => k[1])
			? ItUi.bars(kinds.map(([label, count, , colour]) => [label, count, colour]), (label) => drills[label])
			: ItUi.empty();
		this.$root.find(".it-type-bars").html(html);
	}

	render_cards(c, team) {
		const to = (tab, scope) => ({ tab, scope });
		// Assets are not split by company, so say so when the page is not on CPC only.
		const asset_note = (text) => (ItFilters.company_scope === "CPC" ? text : `${text}, CPC only`);
		// The line under a card: what the average team member has. Totals have no average.
		const mean = (key) => ItUi.team_line(team && team[key], team && team.size);
		this.$root.find(".it-summary").html([
			ItUi.stat("Tickets Raised", c.tickets_raised, "Requested in the period", "blue", to("tickets", "raised"), mean("tickets_assigned")),
			ItUi.stat("Tickets Closed", c.tickets_closed, "Closed in the period", "green", to("tickets", "closed"), mean("tickets_closed")),
			ItUi.stat("Tasks Started", c.tasks_started, "Planned or created in the period", "purple", to("tasks", "started"), mean("tasks_assigned")),
			ItUi.stat("Tasks Done", c.tasks_done, "Completed in the period", "purple", to("tasks", "done"), mean("tasks_done")),
			ItUi.stat("Assets Added", c.assets_added, asset_note("In the selected period"), "amber", to("assets", "added"), mean("assets_added")),
			ItUi.stat("Total IT Assets", c.assets_total, asset_note("All records"), "navy", to("assets", "all")),
			ItUi.stat("SIMs Added", c.sims_added, "In the selected period", "teal", to("sims", "added"), mean("sims_added")),
			ItUi.stat("Total SIMs", c.sims_total, "All records", "navy", to("sims", "all")),
		].join(""));
	}

	// ---- Daily Activity: the same data in several shapes, chosen by the user and remembered

	chart_controls() {
		const options = (items, current) => items.map(([key, label]) =>
			`<option value="${key}" ${key === current ? "selected" : ""}>${__(label)}</option>`).join("");
		const chart = this.chart;
		return `<select class="it-chart-type form-control input-xs">${options(IT_CHART_TYPES, chart.type)}</select>
			<select class="it-chart-group form-control input-xs">${options(IT_CHART_GROUPS, chart.group)}</select>`;
	}

	saved(key, fallback) {
		try {
			return localStorage.getItem(`it_kpi_chart_${key}`) || fallback;
		} catch (e) {
			return fallback;
		}
	}

	set_chart(key, value) {
		this.chart[key] = value;
		try {
			localStorage.setItem(`it_kpi_chart_${key}`, value);
		} catch (e) {}
		this.sync_controls();
		this.draw_trend();
	}

	// Totals views have no time axis, so the grouping choice is switched off for them.
	sync_controls() {
		const totals = this.chart.type === "donut";
		this.$root.find(".it-chart-group").prop("disabled", totals).val(this.chart.group);
		this.$root.find(".it-chart-type").val(this.chart.type);
	}

	render_trend(trend) {
		this.trend = trend;
		this.sync_controls();
		this.draw_trend();
	}

	draw_trend() {
		// Drop the old chart first, or its resize watcher fires on a removed element.
		if (this.chart_obj) {
			try { this.chart_obj.destroy(); } catch (e) {}
			this.chart_obj = null;
		}
		const el = this.$root.find(".it-trend").empty()[0];
		const trend = this.trend;
		if (!trend || !trend.series.some((s) => s.values.some(Boolean))) {
			el.innerHTML = ItUi.empty();
			return;
		}
		const { type, group } = this.chart;
		if (type === "table") return this.draw_table(el, this.group_trend(trend, group));
		// Each chart gets its own element, so a chart that is still finishing cannot touch the next one.
		const host = el.appendChild(document.createElement("div"));
		const chart = type === "donut"
			? this.draw_donut(host, trend.series)
			: this.draw_axis_chart(host, this.group_trend(trend, group), type);
		this.chart_obj = this.guard(chart);
	}

	// The chart library keeps redrawing on window resize, even for a chart that was replaced a moment ago,
	// and then fails on its removed element. A replaced chart must simply stop drawing.
	guard(chart) {
		const draw = chart.draw.bind(chart);
		const destroy = chart.destroy.bind(chart);
		chart.draw = (...args) => (chart.dead || !chart.parent.isConnected ? undefined : draw(...args));
		chart.destroy = () => {
			chart.dead = true;
			destroy();
		};
		return chart;
	}

	// Sum the daily values into weeks (Monday start) or months.
	group_trend({ dates, series }, mode) {
		if (mode === "day") {
			return { labels: dates.map((d) => moment(d).format("DD/MM")), series, dates_count: dates.length };
		}
		const key = (d) => (mode === "week" ? moment(d).startOf("isoWeek") : moment(d).startOf("month")).format("YYYY-MM-DD");
		const keys = [...new Set(dates.map(key))];
		const label = (k) => (mode === "week" ? `${__("Wk")} ${moment(k).format("DD/MM")}` : moment(k).format("MMM YY"));
		const summed = series.map((s) => {
			const totals = Object.fromEntries(keys.map((k) => [k, 0]));
			dates.forEach((d, i) => (totals[key(d)] += s.values[i]));
			return { name: s.name, values: keys.map((k) => totals[k]) };
		});
		return { labels: keys.map(label), series: summed, dates_count: keys.length };
	}

	// Line, area, bars and stacked bars share one setup. Dots only show while the points stay readable.
	draw_axis_chart(el, { labels, series, dates_count }, type) {
		const bars = type === "bar" || type === "stacked";
		return new frappe.Chart(el, {
			type: bars ? "bar" : "line",
			height: 260,
			colors: IT_TREND_COLOURS,
			axisOptions: { xIsSeries: true, xAxisMode: "tick", yAxisMode: "span" },
			lineOptions: { regionFill: type === "area" ? 1 : 0, hideDots: dates_count > 31 ? 1 : 0, dotSize: 4 },
			barOptions: { stacked: type === "stacked" ? 1 : 0, spaceRatio: 0.4 },
			data: { labels, datasets: series.map((s) => ({ name: __(s.name), values: s.values })) },
		});
	}

	draw_donut(el, series) {
		return new frappe.Chart(el, {
			type: "donut",
			height: 260,
			colors: IT_TREND_COLOURS,
			data: {
				labels: series.map((s) => __(s.name)),
				datasets: [{ values: series.map((s) => s.values.reduce((a, b) => a + b, 0)) }],
			},
		});
	}

	draw_table(el, { labels, series }) {
		const head = [["Period"], ...series.map((s) => [s.name, true]), ["Total", true]];
		const rows = labels.map((label, i) => {
			const values = series.map((s) => s.values[i]);
			const cells = values.map((v) => `<td class="num">${v || `<span class="text-muted">0</span>`}</td>`).join("");
			return `<tr><td>${ItUi.esc(label)}</td>${cells}<td class="num"><b>${values.reduce((a, b) => a + b, 0)}</b></td></tr>`;
		});
		const totals = series.map((s) => s.values.reduce((a, b) => a + b, 0));
		rows.push(`<tr class="kpi-total"><td>${__("Total")}</td>${totals.map((t) => `<td class="num">${t}</td>`).join("")}
			<td class="num">${totals.reduce((a, b) => a + b, 0)}</td></tr>`);
		el.innerHTML = `<div class="kpi-scroll" style="max-height:340px;overflow:auto">${ItUi.table(head, rows)}</div>`;
	}
}
