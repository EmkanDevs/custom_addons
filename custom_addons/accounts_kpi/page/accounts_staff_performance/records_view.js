// Records of one document type: cards, the By and By Project tables, and the document list.
// Every card, row and number sets what the list below shows, and the list says so.

const AC_STATUSES = [["all", "All"], ["submitted", "Submitted"], ["draft", "Draft"]];

class AcRecordsView {
	// `source` is {key, doctype, by_label, amount_label} from the page context.
	constructor({ parent, call, source }) {
		this.call = call; // (method, args) -> Promise
		this.source = source;
		this.state = this.default_state();
		this.$root = $(`
			<div>
				<div class="kpi-cards ac-cards"></div>
				<div class="kpi-grid-2">
					<div class="kpi-box"><div class="kpi-box-title">${__("By {0}", [__(source.by_label)])}</div><div class="kpi-scroll ac-by"></div></div>
					<div class="kpi-box"><div class="kpi-box-title">${__("By Project")}</div><div class="kpi-scroll ac-projects"></div></div>
				</div>
			</div>`).appendTo(parent);
		this.details = new AcPagedTable({
			parent: this.$root,
			title: __("{0} Details", [__(source.doctype)]),
			columns: this.columns(),
			searchable: true,
			fetch: (offset, limit, search) =>
				this.call("get_document_rows", { kind: source.key, ...this.state, limit, offset, search }),
		});
		this.$root.on("click", "[data-drill]", (e) => this.apply(AcUi.read_drill(e.currentTarget), true));
		// The status buttons and the chip narrow the same list, so a typed search stays.
		this.$root.on("click", ".ac-status", (e) => this.apply({ ...this.state, status: $(e.currentTarget).data("status") }, false, true));
		this.$root.on("click", ".ac-clear", () => this.apply({ status: this.state.status }, false, true));
	}

	default_state() {
		return { status: "all", by: null, proj: null };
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
			if (token === this.token) this.render(data);
		});
		this.refresh_details();
	}

	render({ cards, by_dimension, by_project }) {
		const s = this.source;
		this.$root.find(".kpi-cards").html([
			AcUi.stat(s.title, cards.docs, __("Posted in the period"), s.colour, { status: "all" }),
			AcUi.stat("Submitted", cards.submitted, __("Final documents"), "green", { status: "submitted" }, "check"),
			AcUi.stat("Drafts", cards.drafts, __("Not yet submitted"), "amber", { status: "draft" }, "clock"),
			AcUi.stat(s.amount_label, AcUi.money(cards.amount, 0), __("Drafts and submitted"), "navy", { status: "all" }, "money"),
		].join(""));
		this.$root.find(".ac-by").html(this.group_table(s.by_label, by_dimension, "by"));
		this.$root.find(".ac-projects").html(this.group_table("Project", by_project, "proj"));
		this.mark_cards();
	}

	// One row per By value or project: documents and amount. A click lists those documents.
	group_table(label, rows, key) {
		const head = [[label], ["Documents", true], [this.source.amount_label, true]];
		const body = rows.map((r) => {
			const at = { status: this.state.status, [key]: r.label };
			return `<tr><td><a class="it-drill" ${AcUi.drill_attr(at)}>${AcUi.esc(__(r.label))}</a></td>
				<td class="num">${r.docs}</td><td class="num">${AcUi.money(r.amount)}</td></tr>`;
		});
		return AcUi.table(head, body);
	}

	columns() {
		const e = AcUi.esc;
		const s = this.source;
		return [
			{ label: s.doctype, cell: (r) => `<a class="it-doc" data-doctype="${e(s.doctype)}" data-name="${e(r.name)}"><b>${e(r.name)}</b></a>` },
			{ label: "Posting Date", cell: (r) => AcUi.date(r.posting_date) },
			{ label: s.by_label, cell: (r) => e(__(r.dimension)) },
			{ label: "Project", cell: (r) => AcUi.text_or_dash(r.project) },
			{ label: s.amount_label, num: true, cell: (r) => AcUi.money(r.amount) },
			{ label: "Status", cell: (r) => AcUi.pill(r.status) },
			{ label: "Created By", cell: (r) => AcUi.people(r.owner_name) },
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
		AcUi.mark_active(this.$root.find(".kpi-cards"), (d) => d.status === s.status && !s.by && !s.proj);
	}

	actions_html() {
		const s = this.state;
		const button = ([status, label]) =>
			`<a class="ac-status btn btn-xs ${s.status === status ? "btn-primary" : "btn-default"}" data-status="${status}">${__(label)}</a>`;
		const label = [s.by, s.proj].filter(Boolean).map((v) => AcUi.esc(__(v))).join(" / ");
		const filter = label ? `<a class="ac-clear" style="margin-right:8px">${label} &times;</a>` : "";
		return `<span style="float:right">${filter}${AC_STATUSES.map(button).join(" ")}</span>`;
	}
}
