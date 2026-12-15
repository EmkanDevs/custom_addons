// Dashboard tab: one card per document type, a daily trend, and the records behind them.
// The records of the document types sit under one switch, so there is one tab, not six.

// One colour per document type, in the order of the sources. Cards, bars and the chart agree.
const PU_TREND_COLOURS = ["#0d9488", "#d97706", "#2563eb", "#7c3aed", "#16a34a", "#475569", "#dc2626", "#db2777", "#4f46e5"];
const PU_CHART_TYPES = [["line", "Line"], ["area", "Area"], ["bar", "Bars"], ["stacked", "Stacked bars"], ["donut", "Donut (totals)"], ["table", "Table"]];
const PU_CHART_GROUPS = [["day", "By day"], ["week", "By week"], ["month", "By month"]];
const PU_CARD_HINT = "Documents created by the team and posted in the period. Cancelled ones are not counted. The arrow is the change against the same number of days just before. Days to submit is the time from creation to the last save of submitted documents.";
const PU_MEASURES = [["documents", "Documents"], ["amount", "Amount"]];

class PuDashboard {
	constructor({ parent, call, sources, personal, on_drill }) {
		this.call = call; // (method, args) -> Promise, used by the record views
		this.personal = personal; // () -> true when the page shows one person
		this.sources = sources;
		this.detail = sources[0].key;
		this.detail_opts = {};
		this.chart = { type: this.saved("type", "line"), group: this.saved("group", "day"), measure: this.saved("measure", "documents") };
		const switch_html = sources.map((s) =>
			`<a class="it-detail-btn btn btn-sm btn-default" data-detail="${s.key}">${__(s.title)}</a>`).join(" ");
		const panes = sources.map((s) => `<div class="it-detail-pane" data-detail="${s.key}" style="display:none"></div>`).join("");
		this.$root = $(`
			<div>
				<div class="pu-todo-slot"></div>
				<div class="kpi-cards pu-summary"></div>
				<div class="pu-compare-note text-muted"></div>
				<div class="kpi-grid-2">
					<div class="kpi-box"><div class="kpi-box-title">${__("Documents by Type")}</div><div class="it-type-bars"></div></div>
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
		this.$root.find(".pu-summary").html(PuUi.skeleton(sources.length));
		this.todo = new PuTodo({ parent: this.$root.find(".pu-todo-slot"), call, personal, on_drill });
		this.build_views();
		["type", "group", "measure"].forEach((key) =>
			this.$root.on("change", `.it-chart-${key}`, (e) => this.set_chart(key, e.target.value)));
		this.$root.on("click", ".pu-summary [data-drill], .it-type-bars [data-drill]", (e) => this.open_card(PuUi.read_drill(e.currentTarget)));
		this.$root.on("click", ".it-detail-btn", (e) => this.show_detail($(e.currentTarget).data("detail"), {}));
	}

	build_views() {
		const pane = (key) => this.$root.find(`.it-detail-pane[data-detail=${key}]`);
		this.views = Object.fromEntries(this.sources.map((source) =>
			[source.key, new PuRecordsView({ parent: pane(source.key), call: this.call, source })]));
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
		const team = this.personal() ? this.call("get_team_average") : Promise.resolve(null);
		Promise.all([this.call("get_dashboard"), team]).then(([data, avg]) => {
			if (token === this.token) this.render(data, avg && avg.available ? avg : null);
		});
		this.show_detail(this.detail, this.detail_opts);
		this.detail_opts = {};
	}

	// A card shows its records below and scrolls to them.
	open_card({ kind }) {
		this.show_detail(kind, {}, true);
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

	render({ types, trend, previous }, team = null) {
		const by_key = Object.fromEntries(this.sources.map((s) => [s.key, s]));
		this.render_cards(types, by_key, previous, team);
		this.render_type_bars(types, by_key);
		this.trend = trend;
		this.sync_controls();
		this.draw_trend();
	}

	// One card per document type: the count, the amount under it, the change against the previous period,
	// and the average days a submitted document took.
	render_cards(types, by_key, previous, team) {
		const fmt = (d) => moment(d).format("DD MMM YYYY");
		const range = `${fmt(previous.from_date)} ${__("to")} ${fmt(previous.to_date)}`;
		this.$root.find(".pu-compare-note").text(
			`${__("Arrows compare with the same number of days just before: {0}.", [range])} ${__("Days to submit = creation to last save of submitted documents.")}`
		);
		this.$root.find(".pu-summary").html(types.map((t) => {
			const s = by_key[t.key];
			// The line under the count: the amount if the type has one, else its quantity, else what it counts.
			const sub = s.amount_label ? `${PuUi.money(t.amount, 0)} ${__(s.amount_label)}`
				: s.qty_label ? `${t.qty.toLocaleString()} ${__(s.qty_label)}` : __(s.submittable ? "In the period" : "Created in the period");
			const tip = `${__("Previous period")} (${range}): ${t.prev_docs}`;
			const days = t.avg_days == null ? "" : `<span class="pu-days" title="${__("Average days to submit")}">${t.avg_days} ${__("days to submit")}</span>`;
			const extra = `<div class="pu-card-foot">${PuUi.change(t.docs, t.prev_docs, tip)}${days}${PuUi.hint(PU_CARD_HINT)}</div>${PuUi.team_line(team && team.types[t.key].docs, team && team.size)}`;
			return PuUi.stat(s.title, t.docs, sub, s.colour, { kind: t.key }, "doc", extra);
		}).join(""));
	}

	// One bar per document type, biggest first. A click shows its records.
	render_type_bars(types, by_key) {
		const rows = types.map((t) => [by_key[t.key].title, t.docs, by_key[t.key].colour, t.key]).sort((a, b) => b[1] - a[1]);
		const kinds = Object.fromEntries(rows.map(([label, , , key]) => [label, { kind: key }]));
		const html = rows.some((r) => r[1]) ? PuUi.bars(rows.map(([label, n, colour]) => [label, n, colour]), (label) => kinds[label]) : PuUi.empty();
		this.$root.find(".it-type-bars").html(html);
	}

	// ---- Daily Activity: the same data in several shapes, chosen by the user and remembered

	chart_controls() {
		const options = (items, current) => items.map(([key, label]) =>
			`<option value="${key}" ${key === current ? "selected" : ""}>${__(label)}</option>`).join("");
		const c = this.chart;
		return `<select class="it-chart-measure form-control input-xs">${options(PU_MEASURES, c.measure)}</select>
			<select class="it-chart-type form-control input-xs">${options(PU_CHART_TYPES, c.type)}</select>
			<select class="it-chart-group form-control input-xs">${options(PU_CHART_GROUPS, c.group)}</select>`;
	}

	saved(key, fallback) {
		try {
			return localStorage.getItem(`pu_kpi_chart_${key}`) || fallback;
		} catch (e) {
			return fallback;
		}
	}

	set_chart(key, value) {
		this.chart[key] = value;
		try {
			localStorage.setItem(`pu_kpi_chart_${key}`, value);
		} catch (e) {}
		this.sync_controls();
		this.draw_trend();
	}

	// Totals views have no time axis, so the grouping choice is switched off for them.
	sync_controls() {
		this.$root.find(".it-chart-group").prop("disabled", this.chart.type === "donut").val(this.chart.group);
		this.$root.find(".it-chart-type").val(this.chart.type);
		this.$root.find(".it-chart-measure").val(this.chart.measure);
	}

	draw_trend() {
		// Drop the old chart first, or its resize watcher fires on a removed element.
		if (this.chart_obj) {
			try { this.chart_obj.destroy(); } catch (e) {}
			this.chart_obj = null;
		}
		const el = this.$root.find(".it-trend").empty()[0];
		const series = this.trend && this.trend[this.chart.measure];
		if (!series || !series.some((s) => s.values.some(Boolean))) {
			el.innerHTML = PuUi.empty();
			return;
		}
		const { type, group } = this.chart;
		const trend = { dates: this.trend.dates, series };
		if (type === "table") return this.draw_table(el, this.group_trend(trend, group));
		// Each chart gets its own element, so a chart that is still finishing cannot touch the next one.
		const host = el.appendChild(document.createElement("div"));
		const chart = type === "donut" ? this.draw_donut(host, series) : this.draw_axis_chart(host, this.group_trend(trend, group), type);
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
		if (mode === "day") return { labels: dates.map((d) => moment(d).format("DD/MM")), series, dates_count: dates.length };
		const key = (d) => (mode === "week" ? moment(d).startOf("isoWeek") : moment(d).startOf("month")).format("YYYY-MM-DD");
		const keys = [...new Set(dates.map(key))];
		const label = (k) => (mode === "week" ? `${__("Wk")} ${moment(k).format("DD/MM")}` : moment(k).format("MMM YY"));
		const summed = series.map((s) => {
			const totals = Object.fromEntries(keys.map((k) => [k, 0]));
			dates.forEach((d, i) => (totals[key(d)] += s.values[i]));
			return { name: s.name, values: keys.map((k) => Math.round(totals[k] * 100) / 100) };
		});
		return { labels: keys.map(label), series: summed, dates_count: keys.length };
	}

	// Line, area, bars and stacked bars share one setup. Dots only show while the points stay readable.
	draw_axis_chart(el, { labels, series, dates_count }, type) {
		const bars = type === "bar" || type === "stacked";
		return new frappe.Chart(el, {
			type: bars ? "bar" : "line",
			height: 260,
			colors: PU_TREND_COLOURS,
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
			colors: PU_TREND_COLOURS,
			data: { labels: series.map((s) => __(s.name)), datasets: [{ values: series.map((s) => s.values.reduce((a, b) => a + b, 0)) }] },
		});
	}

	draw_table(el, { labels, series }) {
		const money = this.chart.measure === "amount";
		const show = (v) => (money ? PuUi.money(v) : v);
		const sum = (values) => values.reduce((a, b) => a + b, 0);
		const head = [["Period"], ...series.map((s) => [s.name, true]), ["Total", true]];
		const rows = labels.map((label, i) => {
			const values = series.map((s) => s.values[i]);
			const cells = values.map((v) => `<td class="num">${v ? show(v) : `<span class="text-muted">0</span>`}</td>`).join("");
			return `<tr><td>${PuUi.esc(label)}</td>${cells}<td class="num"><b>${show(sum(values))}</b></td></tr>`;
		});
		const totals = series.map((s) => sum(s.values));
		rows.push(`<tr class="kpi-total"><td>${__("Total")}</td>${totals.map((t) => `<td class="num">${show(t)}</td>`).join("")}
			<td class="num">${show(sum(totals))}</td></tr>`);
		el.innerHTML = `<div class="kpi-scroll" style="max-height:340px;overflow:auto">${PuUi.table(head, rows)}</div>`;
	}
}
