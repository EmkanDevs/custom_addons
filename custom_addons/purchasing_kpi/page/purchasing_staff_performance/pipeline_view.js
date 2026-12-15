// Pipeline tab: where each purchase request of the period is, from request to order, and how long each step takes.

const PU_STAGE_COLOURS = { requested: "amber", rfq: "blue", quotation: "purple", ordered: "green" };
const PU_STAGE_ICONS = { requested: "doc", rfq: "clock", quotation: "doc", ordered: "doc" };

class PuPipelineView {
	constructor({ parent, call }) {
		this.call = call; // (method, args) -> Promise
		this.stage = "open";
		this.$root = $(`
			<div>
				<div class="kpi-box"><div class="kpi-box-title">${__("Request to Order")}</div><div class="pu-stages"></div></div>
				<div class="kpi-box"><div class="kpi-box-title">${__("Average Days per Step")}</div><div class="kpi-cards pu-days"></div></div>
			</div>`).appendTo(parent);
		this.details = new PuPagedTable({
			parent: this.$root,
			title: __("Requests"),
			columns: this.columns(),
			searchable: true,
			fetch: (offset, limit, search) => this.call("get_pipeline_rows", { stage: this.stage, limit, offset, search }),
		});
		this.$root.find(".pu-stages").html(`<div class="kpi-cards">${PuUi.skeleton(4)}</div>`);
		this.$root.find(".pu-days").html(PuUi.skeleton(4));
		this.$root.on("click", ".pu-stages [data-drill]", (e) => this.set_stage(PuUi.read_drill(e.currentTarget).kind, true));
		this.$root.on("click", ".pu-stage-btn", (e) => this.set_stage($(e.currentTarget).data("stage"), false, true));
	}

	columns() {
		const e = PuUi.esc;
		return [
			{ label: "Material Request", cell: (r) => `<a class="it-doc" data-doctype="Material Request" data-name="${e(r.name)}"><b>${e(r.name)}</b></a>` },
			{ label: "Requested By", cell: (r) => e(r.title || "-") },
			{ label: "Project", cell: (r) => e(r.project || "-") },
			{ label: "Requested On", cell: (r) => PuUi.date(r.posting_date) },
			{ label: "Quantity", num: true, cell: (r) => (r.qty || 0).toLocaleString() },
			{ label: "Step", cell: (r) => PuUi.pill(this.label(r.stage)) },
			{ label: "Waiting", num: true, cell: (r) => (r.stage === "ordered" ? PuUi.date(r.po_date) : r.age_days === 1 ? __("1 day") : __("{0} days", [r.age_days])) },
		];
	}

	label(stage) {
		return (this.data?.stages.find((s) => s.key === stage) || {}).label || stage;
	}

	reset(opts = {}) {
		this.stage = opts.kind || "open";
		this.details.clear_search();
		this.load();
	}

	load() {
		const token = (this.token = (this.token || 0) + 1);
		this.call("get_pipeline").then((data) => {
			if (token !== this.token) return;
			this.data = data;
			this.$root.find(".pu-stages").html(this.stage_cards(data));
			this.$root.find(".pu-days").html(this.day_cards(data.days));
			this.refresh_details();
		});
	}

	// The same cards as the other tabs. Each counts the requests that reached the step. A request can skip a step
	// (an order with no RFQ), so the share is of all requests, not of the step before.
	stage_cards(data) {
		const cards = data.stages.map((s) => {
			const share = data.total ? Math.round((s.reached / data.total) * 100) : 0;
			const sub =
				s.key === "requested"
					? __("Raised in the period, {0} still waiting for an RFQ", [s.at])
					: s.key === "ordered"
					? __("{0}% of requests", [share])
					: __("{0}% of requests, {1} still waiting here", [share, s.at]);
			return PuUi.stat(s.label, s.reached, sub, PU_STAGE_COLOURS[s.key], { kind: s.key }, PU_STAGE_ICONS[s.key]);
		});
		return `<div class="kpi-cards">${cards.join("")}</div>${this.now_strip(data)}`;
	}

	// One bar split by where the requests are right now. A request counts once, at its furthest step.
	now_strip(data) {
		if (!data.total) return "";
		const parts = data.stages.filter((s) => s.at).map((s) =>
			`<span class="pu-now-seg pu-flow-${PU_STAGE_COLOURS[s.key]}" style="flex:${s.at}" title="${PuUi.esc(__(s.label))}: ${s.at}"></span>`);
		const legend = data.stages.map((s) => `<span class="pu-now-key pu-flow-${PU_STAGE_COLOURS[s.key]}"><i></i>${PuUi.esc(__(s.label))} <b>${s.at}</b></span>`);
		return `<div class="pu-now"><div class="pu-now-title">${__("Where the {0} requests are now", [data.total])}</div>
			<div class="pu-now-bar">${parts.join("")}</div><div class="pu-now-legend">${legend.join("")}</div></div>`;
	}

	day_cards(days) {
		const card = (title, value, sub, colour) =>
			PuUi.stat(title, value === null ? "-" : value, value === null ? __("No request has both steps yet") : sub, colour, {}, "clock");
		return [
			card("Request to RFQ", days.days_to_rfq, __("Average days"), "amber"),
			card("RFQ to Quotation", days.days_to_quotation, __("Average days"), "blue"),
			card("Quotation to Order", days.days_to_order, __("Average days"), "purple"),
			card("Request to Order", days.days_total, __("Average days, start to end"), "green"),
		].join("");
	}

	set_stage(stage, scroll = false, keep_search = false) {
		this.stage = stage;
		if (!keep_search) this.details.clear_search();
		this.refresh_details();
		if (scroll) this.details.$root[0].scrollIntoView({ behavior: "smooth", block: "start" });
	}

	refresh_details() {
		const button = (stage, label) =>
			`<a class="pu-stage-btn btn btn-xs ${this.stage === stage ? "btn-primary" : "btn-default"}" data-stage="${stage}">${__(label)}</a>`;
		this.details.set_actions(
			`<span style="float:right">${button("open", "Not ordered yet")} ${button("all", "All requests")}</span>`
		);
		this.details.load(0);
		PuUi.mark_active(this.$root.find(".pu-stages"), (d) => d.kind === this.stage);
	}
}
