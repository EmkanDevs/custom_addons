// Needs Attention tab: drafts that have waited, and records that look wrong, as counts and one list.

class PuAttentionView {
	constructor({ parent, call }) {
		this.call = call; // (method, args) -> Promise
		this.kind = "pending";
		this.$root = $(`
			<div>
				<div class="kpi-box"><div class="kpi-box-title">${__("Pending")}</div><div class="kpi-cards it-pending"></div></div>
				<div class="kpi-box"><div class="kpi-box-title">${__("Accuracy and Data Quality")}</div><div class="kpi-cards it-accuracy"></div></div>
			</div>`).appendTo(parent);
		this.details = new PuPagedTable({
			parent: this.$root,
			title: __("Records"),
			columns: this.columns(),
			searchable: true,
			fetch: (offset, limit, search) => this.call("get_attention_rows", { kind: this.kind, limit, offset, search }),
		});
		this.$root.on("click", "[data-drill]", (e) => this.set_kind(PuUi.read_drill(e.currentTarget).kind, true));
		// The two group buttons narrow the same list, so a typed search stays.
		this.$root.on("click", ".it-group", (e) => this.set_kind($(e.currentTarget).data("kind"), false, true));
	}

	columns() {
		const e = PuUi.esc;
		return [
			{ label: "Issue", cell: (r) => e(__(r.label)) },
			{ label: "Document", cell: (r) => `<a class="it-doc" data-doctype="${e(r.doctype)}" data-name="${e(r.name)}"><b>${e(r.name)}</b></a>` },
			{ label: "Type", cell: (r) => e(__(r.title || "-")) },
			{ label: "Created By", cell: (r) => PuUi.people(r.who) },
			{ label: "Since", cell: (r) => PuUi.date(r.since) },
			{ label: "Age (days)", num: true, cell: (r) => r.age_days },
		];
	}

	// opts.kind comes from a click on a count in the Performance Report.
	reset(opts = {}) {
		this.kind = opts.kind || "pending";
		this.details.clear_search();
		this.load();
	}

	load() {
		const token = (this.token = (this.token || 0) + 1);
		this.call("get_attention").then((data) => {
			if (token !== this.token) return;
			this.$root.find(".it-pending").html(this.cards(data.pending, "clock"));
			this.$root.find(".it-accuracy").html(this.cards(data.accuracy, "alert"));
			this.mark_cards();
		});
		this.refresh_details();
	}

	// Count cards that show their records when clicked.
	cards(tiles, icon) {
		return tiles.map((t) => PuUi.stat(t.title, t.count, __(t.sub), t.colour, { kind: t.kind }, icon)).join("");
	}

	set_kind(kind, scroll = false, keep_search = false) {
		this.kind = kind;
		if (!keep_search) this.details.clear_search();
		this.refresh_details();
		if (scroll) this.details.$root[0].scrollIntoView({ behavior: "smooth", block: "start" });
	}

	refresh_details() {
		const button = (kind, label) =>
			`<a class="it-group btn btn-xs ${this.kind === kind ? "btn-primary" : "btn-default"}" data-kind="${kind}">${__(label)}</a>`;
		this.details.set_actions(`<span style="float:right">${button("pending", "All pending")} ${button("accuracy", "All accuracy issues")}</span>`);
		this.details.load(0);
		this.mark_cards();
	}

	mark_cards() {
		PuUi.mark_active(this.$root, (d) => d.kind === this.kind);
	}
}
