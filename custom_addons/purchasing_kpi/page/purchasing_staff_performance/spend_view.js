// Spend tab: where the money of the period went, from the submitted purchase orders.

class PuSpendView {
	// on_drill opens the purchase orders behind a supplier or a project on the Dashboard tab.
	constructor({ parent, call, on_drill }) {
		this.call = call; // (method, args) -> Promise
		this.on_drill = on_drill;
		this.$root = $(`
			<div>
				<div class="kpi-box"><div class="kpi-box-title">${__("Spend")}</div><div class="kpi-cards pu-spend-cards"></div></div>
				<div class="pu-spend-top">
					<div class="kpi-box"><div class="kpi-box-title">${__("Spend by Month")}</div><div class="pu-spend-months"></div></div>
					<div class="kpi-box"><div class="kpi-box-title">${__("Supplier Concentration")}</div><div class="pu-spend-donut"></div></div>
				</div>
				<div class="pu-spend-grid">
					<div class="kpi-box"><div class="kpi-box-title">${__("Top Suppliers")}</div><div class="pu-spend-suppliers"></div></div>
					<div class="kpi-box"><div class="kpi-box-title">${__("Top Projects")}</div><div class="pu-spend-projects"></div></div>
					<div class="kpi-box"><div class="kpi-box-title">${__("Top Item Groups")}
						<span class="pu-hint" title="${__("Line amounts, before tax, so the total differs a little from the order total.")}">?</span></div>
						<div class="pu-spend-groups"></div></div>
				</div>
			</div>`).appendTo(parent);
		this.$root.find(".pu-spend-cards").html(PuUi.skeleton(5));
		this.$root.on("click", ".pu-spend-grid [data-drill]", (e) => this.on_drill({ tab: "dashboard", kind: "purchase_order", status: "submitted", ...PuUi.read_drill(e.currentTarget) }));
	}

	load() {
		const token = (this.token = (this.token || 0) + 1);
		this.call("get_spend").then((data) => {
			if (token !== this.token) return;
			this.$root.find(".pu-spend-cards").html(this.cards(data.cards));
			this.$root.find(".pu-spend-months").html(this.months(data.months));
			this.$root.find(".pu-spend-donut").html(this.donut(data.cards));
			this.$root.find(".pu-spend-suppliers").html(this.ranking(data.suppliers, (r) => ({ by_key: "title", by_value: r.label })));
			this.$root.find(".pu-spend-projects").html(this.ranking(data.projects, (r) => ({ proj: r.key })));
			this.$root.find(".pu-spend-groups").html(this.ranking(data.groups, null));
		});
	}

	cards(c) {
		const none = {};
		return [
			PuUi.stat("Total Spend", PuUi.money(c.total, 0), __("{0} purchase orders", [c.docs]), "blue", none, "doc"),
			PuUi.stat("Average Order", PuUi.money(c.average, 0), __("Per purchase order"), "purple", none, "doc"),
			PuUi.stat("Suppliers Used", c.suppliers, __("Distinct suppliers"), "green", none, "doc"),
			PuUi.stat("Top Supplier Share", `${c.top_share}%`, __("Of the total spend"), "amber", none, "alert"),
			PuUi.stat("Top 3 Suppliers", `${c.top3_share}%`, __("Share of the total spend"), "red", none, "alert"),
		].join("");
	}

	// A column per month. The tallest column is the biggest month.
	months(rows) {
		if (!rows.length) return PuUi.empty();
		const max = Math.max(1, ...rows.map((r) => r.amount));
		const cols = rows.map((r) => `
			<div class="pu-col" title="${PuUi.esc(r.label)}: ${PuUi.esc(PuUi.money(r.amount, 0))}">
				<span class="pu-col-value"><bdi>${PuUi.money(r.amount, 0)}</bdi></span>
				<span class="pu-col-bar"><span style="height:${Math.max((r.amount / max) * 100, 2)}%"></span></span>
				<span class="pu-col-label">${PuUi.esc(r.label)}</span>
				<span class="pu-col-sub">${__("{0} POs", [r.docs])}</span>
			</div>`).join("");
		return `<div class="pu-cols">${cols}</div>`;
	}

	// A ring: the biggest supplier, the next two, and everyone else.
	donut(c) {
		if (!c.docs) return PuUi.empty();
		const one = c.top_share, three = c.top3_share, next_two = Math.max(three - one, 0), rest = Math.max(100 - three, 0);
		const ring = `conic-gradient(var(--pu-d1) 0 ${one}%, var(--pu-d2) ${one}% ${three}%, var(--pu-d3) ${three}% 100%)`;
		const key = (cls, label, value) => `<span class="pu-donut-key"><i class="${cls}"></i>${PuUi.esc(label)}<b>${value.toFixed(1)}%</b></span>`;
		return `<div class="pu-donut-wrap">
			<div class="pu-donut" style="background:${ring}"><div class="pu-donut-hole"><b>${three}%</b><span>${__("top 3")}</span></div></div>
			<div class="pu-donut-legend">${key("pu-d1", __("Top supplier"), one)}${key("pu-d2", __("Next two"), next_two)}${key("pu-d3", __("All others"), rest)}</div>
		</div>`;
	}

	// drill_for(row) gives what a click opens, or null when the rows open nothing.
	ranking(rows, drill_for) {
		if (!rows.length) return PuUi.empty();
		return this.bars(rows.map((r) => ({ ...r, note: `${r.share}%` })), drill_for);
	}

	bars(rows, drill_for) {
		const max = Math.max(1, ...rows.map((r) => r.amount));
		return rows
			.map((r) => `
				<div class="kpi-bar-row pu-spend-row" ${drill_for ? PuUi.drill_attr(drill_for(r)) : ""}>
					<span class="kpi-bar-label" title="${PuUi.esc(r.label)}">${PuUi.esc(__(r.label))}</span>
					<span class="kpi-bar-track"><span class="kpi-bar-fill" style="width:${Math.max((r.amount / max) * 100, 1)}%"></span></span>
					<b class="kpi-bar-count"><bdi>${PuUi.money(r.amount, 0)}</bdi> <span class="text-muted pu-spend-share">${PuUi.esc(r.note)}</span></b>
				</div>`)
			.join("");
	}
}
