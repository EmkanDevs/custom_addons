// Tickets tab: counts by service group and type, and the ticket list.
// Every card, bar and number sets what the list below shows, and the list says so.

const IT_TICKET_SCOPES = [["raised", "Raised in period"], ["closed", "Closed in period"], ["open", "Open now"]];

class ItTicketsView {
	constructor({ parent, call }) {
		this.call = call; // (method, args) -> Promise
		this.state = this.default_state();
		this.$root = $(`
			<div>
				<div class="kpi-cards"></div>
				<div class="kpi-grid-2">
					<div class="kpi-box"><div class="kpi-box-title">${__("Tickets by Service Group")}</div><div class="it-bars"></div></div>
					<div class="kpi-box"><div class="kpi-box-title">${__("Service Group and Type")}</div><div class="kpi-scroll it-services"></div></div>
				</div>
			</div>`).appendTo(parent);
		this.details = new ItPagedTable({
			parent: this.$root,
			title: __("Ticket Details"),
			columns: this.columns(),
			searchable: true,
			fetch: (offset, limit, search) => this.call("get_ticket_rows", { ...this.state, limit, offset, search }),
		});
		this.$root.on("click", "[data-drill]", (e) => this.apply(ItUi.read_drill(e.currentTarget), true));
		// The scope buttons and the chip narrow the same list, so a typed search stays.
		this.$root.on("click", ".it-scope", (e) => this.apply({ ...this.state, scope: $(e.currentTarget).data("scope") }, false, true));
		this.$root.on("click", ".it-clear", () => this.apply({ scope: this.state.scope }, false, true));
	}

	default_state() {
		return { scope: "raised", group: null, type: null };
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
		this.call("get_tickets").then((data) => {
			if (token === this.token) this.render(data);
		});
		this.refresh_details();
	}

	render({ cards, services }) {
		const days = cards.avg_days == null ? "-" : cards.avg_days;
		this.$root.find(".kpi-cards").html([
			ItUi.stat("Tickets Raised", cards.raised, "Requested in the period", "blue", { scope: "raised" }),
			ItUi.stat("Tickets Closed", cards.closed, "Closed in the period", "green", { scope: "closed" }),
			ItUi.stat("Open Now", cards.open_now, "Not yet closed", "amber", { scope: "open" }),
			ItUi.stat("Avg Days to Close", days, "For tickets closed in the period", "navy", { scope: "closed" }),
		].join(""));
		this.$root.find(".it-bars").html(ItUi.bars(this.by_group(services), (group) => ({ scope: "raised", group })));
		this.render_services(services);
		this.mark_cards();
	}

	by_group(services) {
		const totals = {};
		services.forEach((s) => (totals[s.service_group] = (totals[s.service_group] || 0) + s.raised));
		return Object.entries(totals).sort((a, b) => b[1] - a[1]);
	}

	render_services(services) {
		const e = ItUi.esc;
		const head = [["Service Group"], ["Service Type"], ["Raised", true], ["Closed", true], ["Open", true]];
		const body = services.map((s) => {
			const at = (scope) => ({ scope, group: s.service_group, type: s.service_type });
			return `<tr><td>${e(__(s.service_group))}</td>
				<td><a class="it-drill" ${ItUi.drill_attr(at("raised"))}>${e(__(s.service_type))}</a></td>
				<td class="num">${ItUi.link(s.raised, at("raised"))}</td>
				<td class="num">${ItUi.link(s.closed, at("closed"))}</td>
				<td class="num">${ItUi.link(s.open_now, at("open"))}</td></tr>`;
		});
		this.$root.find(".it-services").html(ItUi.table(head, body));
	}

	columns() {
		const e = ItUi.esc;
		return [
			{ label: "Ticket", cell: (r) => `<a class="it-doc" data-doctype="Helpdesk Request" data-name="${e(r.name)}"><b>${e(r.name)}</b></a>` },
			{ label: "Company", show: () => ItFilters.company_scope !== "CPC", cell: (r) => e(r.company || "CPC") },
			{ label: "Raised On", cell: (r) => ItUi.date(r.raised_on) },
			{ label: "Requested By", cell: (r) => e(r.requester || "-") },
			{ label: "Service Group", cell: (r) => e(__(r.service_group)) },
			{ label: "Service Type", cell: (r) => e(__(r.service_type)) },
			{ label: "Status", cell: (r) => ItUi.pill(r.status, r.status === "Closed" ? "green" : "amber") },
			{ label: "Assigned To", cell: (r) => ItUi.people(r.assignees) },
			{ label: "Closed On", cell: (r) => ItUi.date(r.closed_on) },
			{ label: "Days to Close", num: true, cell: (r) => (r.days_to_close == null ? "-" : r.days_to_close) },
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
		ItUi.mark_active(this.$root.find(".kpi-cards"), (d) => d.scope === s.scope && !s.group && !s.type);
	}

	actions_html() {
		const s = this.state;
		const button = ([scope, label]) =>
			`<a class="it-scope btn btn-xs ${s.scope === scope ? "btn-primary" : "btn-default"}" data-scope="${scope}">${__(label)}</a>`;
		const label = [s.group, s.type].filter(Boolean).map((v) => ItUi.esc(__(v))).join(" / ");
		const filter = label ? `<a class="it-clear" style="margin-right:8px">${label} &times;</a>` : "";
		return `<span style="float:right">${filter}${IT_TICKET_SCOPES.map(button).join(" ")}</span>`;
	}
}
