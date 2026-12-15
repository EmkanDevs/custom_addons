// Records of one document type: cards, the By tables and the document list.
// Every card, row and number sets what the list below shows, and the list says so.
// The columns, By tables and cards all come from the type's definition (sources.py), so a new type needs no new code here.

const PU_STATUSES = [["all", "All"], ["submitted", "Submitted"], ["draft", "Draft"]];

class PuRecordsView {
	// `source` is one entry of the page context: {key, doctype, title, columns, breakdowns, ...}.
	constructor({ parent, call, source }) {
		this.call = call; // (method, args) -> Promise
		this.source = source;
		this.by_table = source.breakdowns.length ? source.breakdowns[0].key : null; // the By table on show
		this.data = null;
		this.state = this.default_state();
		const project_box = source.has_project
			? `<div class="kpi-box"><div class="kpi-box-title">${__("By Project")}</div><div class="kpi-scroll pu-projects"></div></div>` : "";
		this.$root = $(`
			<div>
				<div class="pu-note text-muted">${PuUi.esc(__(source.note || ""))}</div>
				<div class="kpi-cards pu-cards"></div>
				<div class="kpi-grid-2">
					<div class="kpi-box">
						<div class="kpi-box-title"><span>${__("By")}</span><span class="pu-by-switch"></span></div>
						<div class="kpi-scroll pu-by"></div>
					</div>
					${project_box}
				</div>
			</div>`).appendTo(parent);
		this.details = new PuPagedTable({
			parent: this.$root,
			title: __("{0} Details", [__(source.doctype)]),
			columns: this.columns(),
			searchable: true,
			fetch: (offset, limit, search) =>
				this.call("get_document_rows", { kind: source.key, ...this.state, limit, offset, search }),
		});
		this.$root.on("click", "[data-drill]", (e) => this.apply(PuUi.read_drill(e.currentTarget), true));
		this.$root.on("click", ".pu-by-pill", (e) => this.set_by_table($(e.currentTarget).data("by")));
		// The status buttons and the chip narrow the same list, so a typed search stays.
		this.$root.on("click", ".pu-status", (e) => this.apply({ ...this.state, status: $(e.currentTarget).data("status") }, false, true));
		this.$root.on("click", ".pu-clear", () => this.apply({ status: this.state.status }, false, true));
	}

	default_state() {
		return { status: "all", by_key: null, by_value: null, proj: null };
	}

	// opts comes from a click on another tab.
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
		this.call("get_documents", { kind: this.source.key }).then((data) => {
			if (token !== this.token) return;
			this.data = data;
			this.render(data);
		});
		this.refresh_details();
	}

	render({ cards, by_project }) {
		const s = this.source;
		const stats = [PuUi.stat(s.title, cards.docs, __(s.submittable ? "In the period" : "Created in the period"), s.colour, { status: "all" })];
		if (s.submittable) {
			stats.push(PuUi.stat("Submitted", cards.submitted, __("Final documents"), "green", { status: "submitted" }, "check"));
			stats.push(PuUi.stat("Drafts", cards.drafts, __("Not yet submitted"), "amber", { status: "draft" }, "clock"));
		}
		if (s.amount_label) stats.push(PuUi.stat(s.amount_label, PuUi.money(cards.amount, 0), __("Drafts and submitted"), "navy", { status: "all" }, "money"));
		if (s.qty_label) stats.push(PuUi.stat(s.qty_label, cards.qty.toLocaleString(), __("In the period"), "navy", { status: "all" }, "doc"));
		this.$root.find(".pu-cards").html(stats.join(""));
		this.render_by();
		if (s.has_project) this.$root.find(".pu-projects").html(this.group_table("Project", by_project, "proj"));
		this.mark_cards();
	}

	set_by_table(key) {
		this.by_table = key;
		if (this.data) this.render_by();
	}

	// The By table on show, and the pills that switch between them.
	render_by() {
		const s = this.source;
		const pills = s.breakdowns.length > 1
			? s.breakdowns.map((b) => `<a class="pu-by-pill btn btn-xs ${b.key === this.by_table ? "btn-primary" : "btn-default"}" data-by="${b.key}">${__(b.label)}</a>`).join(" ")
			: "";
		this.$root.find(".pu-by-switch").html(pills);
		const b = s.breakdowns.find((x) => x.key === this.by_table);
		this.$root.find(".pu-by").html(b ? this.group_table(b.label, this.data.breakdowns[b.key], "by", b) : PuUi.empty());
	}

	// One row per value: documents, and amount and quantity when the type has them. A click lists those documents.
	group_table(label, rows, key, breakdown = null) {
		const s = this.source;
		const head = [[label], ["Documents", true]];
		if (s.qty_label) head.push([s.qty_label, true]);
		if (s.amount_label) head.push([s.amount_label, true]);
		const show = (value) => (breakdown && breakdown.kind === "date" ? PuUi.date(value) : PuUi.esc(__(value)));
		const body = rows.map((r) => {
			const at = key === "by" ? { status: this.state.status, by_key: breakdown.key, by_value: r.label } : { status: this.state.status, proj: r.key || r.label };
			return `<tr><td><a class="it-drill" ${PuUi.drill_attr(at)}>${show(r.label)}</a></td><td class="num">${r.docs}</td>
				${s.qty_label ? `<td class="num">${r.qty.toLocaleString()}</td>` : ""}
				${s.amount_label ? `<td class="num">${PuUi.money(r.amount)}</td>` : ""}</tr>`;
		});
		return PuUi.table(head, body);
	}

	// One renderer per column kind (see Column in sources.py).
	columns() {
		const e = PuUi.esc;
		const s = this.source;
		const cell = {
			text: (v) => (v ? e(__(v)) : `<span class="text-muted">-</span>`),
			project: (v) => PuUi.text_or_dash(v),
			date: (v) => PuUi.date(v),
			yesno: (v) => PuUi.yesno(v),
			money: (v) => PuUi.money(v),
			qty: (v) => Number(v || 0).toLocaleString(),
			status: (v) => PuUi.pill(v),
			people: (v) => PuUi.people(v),
		};
		const cols = [
			{ label: s.doctype, cell: (r) => `<a class="it-doc" data-doctype="${e(s.doctype)}" data-name="${e(r.name)}"><b>${e(r.name)}</b></a>` },
			{ label: "Date", cell: (r) => PuUi.date(r.posting_date) },
		];
		s.columns.forEach((c) => cols.push({ label: c.label, num: c.kind === "money" || c.kind === "qty", cell: (r) => cell[c.kind](r[c.key]) }));
		return cols;
	}

	refresh_details() {
		this.details.set_actions(this.actions_html());
		this.details.load(0);
		this.mark_cards();
	}

	// A card is active when it describes exactly what the list shows.
	mark_cards() {
		const s = this.state;
		PuUi.mark_active(this.$root.find(".kpi-cards"), (d) => d.status === s.status && !s.by_key && !s.proj);
	}

	// The chip names a project by its name. The code is what the server was asked for.
	project_name(code) {
		const row = code && this.data ? (this.data.by_project || []).find((r) => r.key === code) : null;
		return row ? row.label : code;
	}

	actions_html() {
		const s = this.state;
		const button = ([status, label]) =>
			`<a class="pu-status btn btn-xs ${s.status === status ? "btn-primary" : "btn-default"}" data-status="${status}">${__(label)}</a>`;
		const label = [s.by_value, this.project_name(s.proj)].filter(Boolean).map((v) => PuUi.esc(__(v))).join(" / ");
		const filter = label ? `<a class="pu-clear" style="margin-right:8px">${label} &times;</a>` : "";
		// A type that cannot be submitted has no drafts, so the status buttons would only confuse.
		const buttons = this.source.submittable ? PU_STATUSES.map(button).join(" ") : "";
		return `<span style="float:right">${filter}${buttons}</span>`;
	}
}
