// Needs Attention tab: work that is waiting, and records that look wrong, as counts and one list.
// Also holds the list columns used for any attention record.

class ItAttention {
	// Columns for rows from get_attention_rows.
	static columns() {
		const e = ItUi.esc;
		return [
			{ label: "Issue", cell: (r) => e(__(r.label)) },
			{ label: "Document", cell: (r) =>
				`<a class="it-doc" data-doctype="${e(r.doctype)}" data-name="${e(r.name)}"><b>${e(r.name)}</b></a>` },
			{ label: "Title", cell: (r) => e(r.title || "-") },
			{ label: "Person", cell: (r) => ItUi.people(r.who) },
			{ label: "Since", cell: (r) => ItUi.date(r.since) },
			{ label: "Age (days)", num: true, cell: (r) => r.age_days },
		];
	}

	// Count cards that show their records when clicked. `tiles` come from get_attention.
	static cards(tiles) {
		return tiles.map((t) => ItUi.stat(t.title, t.count, t.sub, t.colour, { kind: t.kind })).join("");
	}
}

class ItAttentionView {
	constructor({ parent, call }) {
		this.call = call; // (method, args) -> Promise
		this.kind = "pending";
		this.$root = $(`
			<div>
				<div class="kpi-box"><div class="kpi-box-title">${__("Pending")}</div><div class="kpi-cards it-pending"></div></div>
				<div class="kpi-box"><div class="kpi-box-title">${__("Accuracy and Data Quality")}</div><div class="kpi-cards it-accuracy"></div></div>
			</div>`).appendTo(parent);
		this.details = new ItPagedTable({
			parent: this.$root,
			title: __("Records"),
			columns: ItAttention.columns(),
			searchable: true,
			fetch: (offset, limit, search) => this.call("get_attention_rows", { kind: this.kind, limit, offset, search }),
		});
		this.$root.on("click", "[data-drill]", (e) => this.set_kind(ItUi.read_drill(e.currentTarget).kind, true));
		// The two group buttons narrow the same list, so a typed search stays.
		this.$root.on("click", ".it-group", (e) => this.set_kind($(e.currentTarget).data("kind"), false, true));
	}

	reset(opts = {}) {
		this.kind = opts.kind || "pending";
		this.details.clear_search();
		this.load();
	}

	load() {
		const token = (this.token = (this.token || 0) + 1);
		this.call("get_attention").then((data) => {
			if (token !== this.token) return;
			this.$root.find(".it-pending").html(ItAttention.cards(data.pending));
			this.$root.find(".it-accuracy").html(ItAttention.cards(data.accuracy));
			this.mark_cards();
		});
		this.refresh_details();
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
		ItUi.mark_active(this.$root, (d) => d.kind === this.kind);
	}
}
