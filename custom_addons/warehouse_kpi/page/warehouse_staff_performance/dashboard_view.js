// Dashboard tab: cards, charts and summary tables (spec 6.6).

const KPI_CARDS = [
	// [title, value key, subtitle, drill, colour]
	["Total Transactions", "transactions", "Submitted documents", "work", "navy"],
	["Total Item Lines", "lines", "Across all documents", "work", "navy"],
	["Purchase Receipts", "Purchase Receipt", "From suppliers", "type:Purchase Receipt", "blue"],
	["Material Returns", "Material Return", "Completed from RMWR", "type:Material Return", "green"],
	["Material Issues", "Material Issue", "Issued from store", "type:Material Issue", "amber"],
	["Stock Transfers", "Stock Transfer", "From source warehouse", "type:Stock Transfer", "purple"],
	["MR Issued", "MR Issued", "Issued by the storekeeper", "type:MR Issued", "green"],
	["Equipment Logs", "Equipment Log", "Assets and light equipment", "type:Equipment Log", "blue"],
	["Corrections", "corrections", "Own documents amended", "special:corrections", "amber"],
	["Cancelled", "cancelled", "Shown separately", "status:Cancelled", "red"],
];

// One colour per transaction type, so a bar keeps its colour whatever its rank.
const KPI_TYPE_COLOURS = {
	"Purchase Receipt": "#2563eb",
	"Material Return": "#16a34a",
	"Petty Cash Receipt": "#0d9488",
	"Other Material Receipt": "#0891b2",
	"Material Issue": "#d97706",
	"Supplier Return": "#dc2626",
	"Stock Transfer": "#7c3aed",
	"Stock Adjustment": "#db2777",
	"Return Request": "#65a30d",
	"MR Created": "#4f46e5",
	"MR Issued": "#059669",
	"Equipment Log": "#475569",
};
const KPI_TYPE_FALLBACK = ["#2563eb", "#16a34a", "#d97706", "#7c3aed", "#0d9488", "#dc2626"];
const KPI_CHART_TYPES = [["line", "Line"], ["area", "Area"], ["bar", "Bars"], ["table", "Table"]];
const KPI_CHART_GROUPS = [["day", "By day"], ["week", "By week"], ["month", "By month"]];

class KpiDashboard {
	constructor({ parent, on_drill }) {
		this.on_drill = on_drill;
		this.esc = frappe.utils.escape_html;
		this.chart = { type: this.saved("type", "line"), group: this.saved("group", "day") };
		this.$root = $(`
			<div>
				<div class="kpi-cards"></div>
				<div class="kpi-grid-2">
					<div class="kpi-box"><div class="kpi-box-title">${__("Transactions by Type")}</div><div class="kpi-type-bars"></div></div>
					<div class="kpi-box kpi-chart-box"><div class="kpi-box-title"><span>${__("Activity Trend")}</span><span class="kpi-chart-controls">${this.chart_controls()}</span></div><div class="kpi-trend"></div></div>
				</div>
				<div class="kpi-grid-3">
					<div class="kpi-box"><div class="kpi-box-title">${__("Received and Issued Quantity")}</div><div class="kpi-qty"></div></div>
					<div class="kpi-box"><div class="kpi-box-title">${__("Material Requests by Type")}</div><div class="kpi-mr"></div></div>
					<div class="kpi-box"><div class="kpi-box-title">${__("Accuracy and Corrections")}</div><div class="kpi-accuracy"></div></div>
				</div>
			</div>
		`).appendTo(parent);
		this.$root.on("click", "[data-drill]", (e) => this.on_drill($(e.currentTarget).data("drill")));
		["type", "group"].forEach((key) =>
			this.$root.on("change", `.kpi-chart-${key}`, (e) => this.set_chart(key, e.target.value)));
	}

	render(data) {
		this.mode = data.mode;
		this.render_banner(data.mode);
		this.render_cards(data.totals);
		this.render_type_bars(data);
		this.render_equipment(data.equipment);
		this.render_trend(data.trend);
		this.render_quantities(data.quantities);
		this.render_material_requests(data.material_requests);
		this.render_accuracy(data.totals);
	}

	// Draft, Cancelled, and Withdrawn filters switch the whole dashboard to those documents.
	render_banner(mode) {
		const text = {
			Draft: "Showing draft documents. They are not counted in evaluation scores.",
			Cancelled: "Showing cancelled documents. They are not counted in evaluation scores.",
			Withdrawn: "Showing withdrawn documents. They are not counted in evaluation scores.",
		}[mode];
		this.$root
			.toggleClass("kpi-mode-draft", mode === "Draft")
			.toggleClass("kpi-mode-cancelled", mode === "Cancelled")
			.toggleClass("kpi-mode-withdrawn", mode === "Withdrawn");
		this.$root.find(".kpi-mode-banner").toggle(!!text).text(text ? __(text) : "");
	}

	render_cards(totals) {
		const basis = { Draft: "Draft documents", Cancelled: "Cancelled documents" }[this.mode];
		const html = KPI_CARDS.map(([title, key, sub, drill, colour]) => {
			const value = totals[key] ?? totals.by_type[key] ?? 0;
			return `
				<div class="kpi-stat kpi-${colour}" data-drill="${drill}">
					<div class="kpi-stat-title">${__(title)}</div>
					<div class="kpi-stat-value">${value.toLocaleString()}</div>
					<div class="kpi-stat-sub">${__(sub)}</div>
				</div>`;
		});
		this.$root.find(".kpi-cards").html(html.join(""));
	}

	// Plain HTML bars (not frappe.Chart): horizontal and clickable, like the prototype.
	render_type_bars(data) {
		const rows = data.chart_types;
		const max = Math.max(1, ...rows.map((r) => r[1]));
		const bars = rows.map(([type, count], i) => `
			<div class="kpi-bar-row" data-drill="type:${this.esc(type)}">
				<span class="kpi-bar-label">${this.esc(__(type))}</span>
				<span class="kpi-bar-track"><span class="kpi-bar-fill" style="width:${(count / max) * 100}%;background:${this.type_colour(type, i)}"></span></span>
				<b class="kpi-bar-count">${count}</b>
			</div>`);
		const opening = data.totals.opening
			? `<div class="kpi-note" data-drill="special:opening">${__("Opening entries, not counted above")}: ${data.totals.opening}</div>`
			: "";
		this.$root.find(".kpi-type-bars").html((bars.join("") || this.empty()) + opening);
	}

	type_colour(type, index) {
		return KPI_TYPE_COLOURS[type] || KPI_TYPE_FALLBACK[index % KPI_TYPE_FALLBACK.length];
	}

	// Equipment Log split under the bars: documents by transaction type, rows by kind.
	render_equipment({ by_type, assets, light }) {
		const parts = by_type.map(([t, n]) => `<a data-drill="elr:${this.esc(t)}">${this.esc(__(t))} ${n}</a>`);
		parts.push(`${__("Assets")} ${assets}`, `${__("Light Equipment")} ${light}`);
		const html = `<div class="kpi-note kpi-elr">${__("Equipment Logs")}: ${parts.join(" &middot; ")}</div>`;
		this.$root.find(".kpi-type-bars").append(html);
	}

	// ---- Activity Trend: the same data as a line, area, bars or a table, by day, week or month

	chart_controls() {
		const options = (items, current) => items.map(([key, label]) =>
			`<option value="${key}" ${key === current ? "selected" : ""}>${__(label)}</option>`).join("");
		return `<select class="kpi-chart-type form-control input-xs">${options(KPI_CHART_TYPES, this.chart.type)}</select>
			<select class="kpi-chart-group form-control input-xs">${options(KPI_CHART_GROUPS, this.chart.group)}</select>`;
	}

	saved(key, fallback) {
		try {
			return localStorage.getItem(`kpi_chart_${key}`) || fallback;
		} catch (e) {
			return fallback;
		}
	}

	set_chart(key, value) {
		this.chart[key] = value;
		try {
			localStorage.setItem(`kpi_chart_${key}`, value);
		} catch (e) {}
		this.draw_trend();
	}

	render_trend(trend) {
		this.trend = trend;
		this.draw_trend();
	}

	trend_colours() {
		return this.mode === "Draft" ? ["#d97706", "#fbbf24"]
			: this.mode === "Cancelled" ? ["#dc2626", "#f87171"]
			: this.mode === "Withdrawn" ? ["#64748b", "#94a3b8"]
			: ["#2563eb", "#0d9488"];
	}

	draw_trend() {
		// Drop the old chart first, or its resize watcher fires on a removed element.
		if (this.chart_obj) {
			try { this.chart_obj.destroy(); } catch (e) {}
			this.chart_obj = null;
		}
		const el = this.$root.find(".kpi-trend").empty()[0];
		const trend = this.trend;
		if (!trend || !trend.transactions.some(Boolean)) {
			el.innerHTML = this.empty();
			return;
		}
		const grouped = this.group_trend(trend, this.chart.group);
		if (this.chart.type === "table") return this.draw_table(el, grouped);
		// Each chart gets its own element, so a chart that is still finishing cannot touch the next one.
		const host = el.appendChild(document.createElement("div"));
		this.chart_obj = this.guard(this.draw_axis_chart(host, grouped, this.chart.type));
	}

	// A replaced chart must simply stop drawing; the library keeps redrawing on window resize.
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
	group_trend(trend, mode) {
		const series = [
			{ name: "Transactions", values: trend.transactions },
			{ name: "Item lines", values: trend.lines },
		];
		const dates = trend.dates;
		if (mode === "day") return { labels: dates.map((d) => moment(d).format("DD/MM")), series, count: dates.length };
		const key = (d) => (mode === "week" ? moment(d).startOf("isoWeek") : moment(d).startOf("month")).format("YYYY-MM-DD");
		const keys = [...new Set(dates.map(key))];
		const label = (k) => (mode === "week" ? `${__("Wk")} ${moment(k).format("DD/MM")}` : moment(k).format("MMM YY"));
		const summed = series.map((s) => {
			const totals = Object.fromEntries(keys.map((k) => [k, 0]));
			dates.forEach((d, i) => (totals[key(d)] += s.values[i]));
			return { name: s.name, values: keys.map((k) => totals[k]) };
		});
		return { labels: keys.map(label), series: summed, count: keys.length };
	}

	draw_axis_chart(el, { labels, series, count }, type) {
		const bars = type === "bar";
		return new frappe.Chart(el, {
			type: bars ? "bar" : "line",
			height: 260,
			colors: this.trend_colours(),
			// Ticks only on the x axis, so only the horizontal grid lines show.
			axisOptions: { xIsSeries: true, xAxisMode: "tick", yAxisMode: "span" },
			// Dots only while the range is short enough to keep them readable.
			lineOptions: { regionFill: type === "area" ? 1 : 0, hideDots: count > 31 ? 1 : 0, dotSize: 4 },
			barOptions: { spaceRatio: 0.4 },
			data: { labels, datasets: series.map((s) => ({ name: __(s.name), values: s.values })) },
		});
	}

	draw_table(el, { labels, series }) {
		const sum = (values) => values.reduce((a, b) => a + b, 0);
		const head = [__("Period"), ...series.map((s) => __(s.name))];
		const rows = labels.map((label, i) => {
			const cells = series.map((s) => `<td class="num">${s.values[i] || `<span class="text-muted">0</span>`}</td>`).join("");
			return `<tr><td>${this.esc(label)}</td>${cells}</tr>`;
		});
		rows.push(`<tr class="kpi-total"><td>${__("Total")}</td>${series.map((s) => `<td class="num">${sum(s.values)}</td>`).join("")}</tr>`);
		el.innerHTML = `<div class="kpi-scroll" style="max-height:300px;overflow:auto">${this.table(head, rows)}</div>`;
	}

	render_quantities(rows) {
		const num = (v) => (v ? v.toLocaleString(undefined, { maximumFractionDigits: 2 }) : "0");
		const body = rows.map((r) => `
			<tr><td><b>${this.esc(r.uom)}</b></td><td class="num">${num(r.received)}</td>
			<td class="num">${num(r.issued)}</td><td class="num">${num(r.transferred)}</td></tr>`);
		const head = [__("Stock UOM"), __("Received"), __("Issued"), __("Transferred")];
		this.$root.find(".kpi-qty").html(this.table(head, body));
	}

	render_material_requests({ rows, total }) {
		const cell = (n, drill) => (n ? `<a data-drill="${drill}">${n}</a>` : `<span class="text-muted">0</span>`);
		const body = rows.map((r) => `
			<tr><td>${this.esc(__(r.type))}</td>
			<td class="num">${cell(r.created, `mr:Created:${r.type}`)}</td>
			<td class="num">${cell(r.issued, `mr:Issued:${r.type}`)}</td></tr>`);
		body.push(`<tr class="kpi-total"><td>${__("Total")}</td><td class="num">${total.created}</td><td class="num">${total.issued}</td></tr>`);
		this.$root.find(".kpi-mr").html(this.table([__("Request Type"), __("Created"), __("Issued")], body));
	}

	render_accuracy(totals) {
		const items = [
			["Corrections", "Own documents later amended", totals.corrections, "special:corrections"],
			["Amended by user", "Amendments this user made", totals.amended, "special:amended"],
			["Cancelled documents", "Not counted as work", totals.cancelled, "status:Cancelled"],
			["Draft documents", "Not yet submitted", totals.drafts, "status:Draft"],
			["Withdrawn documents", "Drafts in Withdrawn state", totals.withdrawn, "status:Withdrawn"],
		];
		const html = items.map(([title, sub, n, drill]) => `
			<div class="kpi-acc" data-drill="${drill}">
				<div><div class="kpi-acc-title">${__(title)}</div><div class="kpi-stat-sub">${__(sub)}</div></div>
				<div class="kpi-acc-value">${n}</div>
			</div>`);
		this.$root.find(".kpi-accuracy").html(html.join(""));
	}

	table(head, body) {
		if (!body.length) return this.empty();
		const th = head.map((h, i) => `<th class="${i ? "num" : ""}">${h}</th>`).join("");
		return `<table class="kpi-table"><thead><tr>${th}</tr></thead><tbody>${body.join("")}</tbody></table>`;
	}

	empty() {
		return `<div class="kpi-empty">${__("No data for these filters")}</div>`;
	}
}
