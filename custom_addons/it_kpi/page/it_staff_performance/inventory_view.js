// IT Assets and SIM Management tabs. Both show the same layout from different config.
// Every card, bar and number sets what the list below shows, and the list says so.

class ItInventoryView {
	// config: {noun, doctype, type_title, overview_api, rows_api}
	constructor({ parent, config, call }) {
		this.config = config;
		this.call = call; // (method, args) -> Promise
		this.state = this.default_state();
		this.$root = $(`
			<div>
				<div class="kpi-cards"></div>
				<div class="kpi-grid-2">
					<div class="kpi-box"><div class="kpi-box-title">${__(config.type_title)}</div><div class="it-bars"></div></div>
					<div class="kpi-box"><div class="kpi-box-title">${__("Summary by Type")}</div><div class="kpi-scroll it-types"></div></div>
				</div>
			</div>`).appendTo(parent);
		this.details = new ItPagedTable({
			parent: this.$root,
			title: `${config.noun} ${__("Details")}`,
			columns: this.columns(),
			searchable: true,
			fetch: (offset, limit, search) => this.call(config.rows_api, { ...this.state, limit, offset, search }),
		});
		this.$root.on("click", "[data-drill]", (e) => this.apply(ItUi.read_drill(e.currentTarget), true));
		// The scope buttons and the chips narrow the same list, so a typed search stays.
		this.$root.on("click", ".it-scope", (e) => this.apply({ ...this.state, scope: $(e.currentTarget).data("scope") }, false, true));
		this.$root.on("click", ".it-clear", (e) => this.apply({ ...this.state, [$(e.currentTarget).data("field")]: null }, false, true));
	}

	default_state() {
		return { scope: "added", type: null, status: null };
	}

	// opts comes from a click on the Dashboard.
	reset(opts = {}) {
		this.state = { ...this.default_state(), ...opts };
		this.details.clear_search();
		this.load();
	}

	apply(drill, scroll = false, keep_search = false) {
		this.state = { ...this.default_state(), ...drill };
		if (!keep_search) this.details.clear_search();
		this.refresh_details();
		if (scroll) this.details.$root[0].scrollIntoView({ behavior: "smooth", block: "start" });
	}

	load() {
		const token = (this.token = (this.token || 0) + 1);
		this.call(this.config.overview_api).then((data) => {
			if (token === this.token) this.render(data);
		});
		this.refresh_details();
	}

	render({ cards, types }) {
		const noun = this.config.noun;
		this.$root.find(".kpi-cards").html([
			ItUi.stat(`Total ${noun}`, cards.total, "All records", "navy", { scope: "all" }),
			ItUi.stat("In Use", cards.in_use, "Current status", "green", { scope: "all", status: "In Use" }),
			ItUi.stat("In Storage", cards.in_storage, "Current status", "amber", { scope: "all", status: "In Storage" }),
			ItUi.stat(`${noun} Added`, cards.added, "In the selected period", this.config.accent, { scope: "added" }),
		].join(""));
		this.$root.find(".it-bars").html(ItUi.bars(types.map((t) => [t.type, t.total]), (type) => ({ scope: "all", type })));
		this.render_types(types);
		this.mark_cards();
	}

	render_types(types) {
		const head = [["Type"], ["Total", true], ["In Use", true], ["In Storage", true], ["Other", true], ["Added", true]];
		const link = (value, drill) => `<td class="num">${ItUi.link(value, drill)}</td>`;
		const body = types.map((t) => `
			<tr><td><a class="it-drill" ${ItUi.drill_attr({ scope: "all", type: t.type })}>${ItUi.esc(__(t.type))}</a></td>
			${link(t.total, { scope: "all", type: t.type })}
			${link(t.in_use, { scope: "all", type: t.type, status: "In Use" })}
			${link(t.in_storage, { scope: "all", type: t.type, status: "In Storage" })}
			${link(t.other, { scope: "all", type: t.type, status: "Other" })}
			${link(t.added, { scope: "added", type: t.type })}</tr>`);
		this.$root.find(".it-types").html(ItUi.table(head, body));
	}

	columns() {
		const e = ItUi.esc;
		return [
			{ label: "Code", cell: (r) =>
				`<a class="it-doc" data-doctype="${e(this.config.doctype)}" data-name="${e(r.name)}"><b>${e(r.label || r.name)}</b></a>` },
			{ label: "Company", show: () => ItFilters.company_scope !== "CPC" && !!this.config.split_by_company,
				cell: (r) => e(r.company || "CPC") },
			{ label: "Type", cell: (r) => e(__(r.type)) },
			{ label: "Details", cell: (r) => e(r.detail || "-") },
			{ label: "Status", cell: (r) => ItUi.pill(r.status) },
			{ label: "Location", cell: (r) => e(r.location || "-") },
			{ label: "Current Holder", cell: (r) => ItUi.people(r.holder) },
			{ label: "Added By", cell: (r) => ItUi.people(r.added_by_name) },
			{ label: "Added On", cell: (r) => ItUi.date(r.creation) },
		];
	}

	refresh_details() {
		this.details.set_actions(this.actions_html());
		this.details.load(0);
		this.mark_cards();
	}

	// A card is active when it describes exactly what the list shows.
	mark_cards() {
		const s = this.state;
		ItUi.mark_active(this.$root.find(".kpi-cards"), (d) =>
			d.scope === s.scope && (d.type || null) === s.type && (d.status || null) === s.status);
	}

	actions_html() {
		const s = this.state;
		const scope = (value, label) =>
			`<a class="it-scope btn btn-xs ${s.scope === value ? "btn-primary" : "btn-default"}" data-scope="${value}">${__(label)}</a>`;
		const chip = (field, label, value) => value
			? `<a class="it-clear" data-field="${field}" style="margin-right:8px">${__(label)}: ${ItUi.esc(__(value))} &times;</a>`
			: "";
		return `<span style="float:right">${chip("type", "Type", s.type)}${chip("status", "Status", s.status)}
			${scope("added", "Added in period")} ${scope("all", "All records")}</span>`;
	}
}
