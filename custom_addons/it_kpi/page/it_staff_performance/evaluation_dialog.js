// New / edit evaluation dialog. Only collects input; the server validates everything.

class ItEvaluationDialog {
	constructor({ form, doc, on_saved }) {
		this.form = form; // from get_evaluation_form
		this.doc = doc; // existing draft, or null
		this.on_saved = on_saved;
		this.questions = doc ? doc.ratings.map((r) => r.question) : form.questions;
		this.ratings = doc ? doc.ratings.map((r) => r.rating || 0) : this.questions.map(() => 0);
		this.build();
	}

	build() {
		this.dialog = new frappe.ui.Dialog({
			title: this.doc ? __("Edit IT Staff Evaluation") : __("New IT Staff Evaluation"),
			size: "large",
			fields: [
				{ fieldname: "it_user", fieldtype: "Link", options: "User", label: __("IT User"), reqd: 1, change: () => this.load_facts(),
					get_query: () => ({ query: "custom_addons.it_kpi.scope.get_it_users_query" }) },
				{ fieldtype: "Column Break" },
				{ fieldname: "from_date", fieldtype: "Date", label: __("From Date"), reqd: 1, change: () => this.load_facts() },
				{ fieldtype: "Column Break" },
				{ fieldname: "to_date", fieldtype: "Date", label: __("To Date"), reqd: 1, change: () => this.load_facts() },
				{ fieldtype: "Section Break" },
				{ fieldname: "facts_html", fieldtype: "HTML" },
				{ fieldname: "ratings_html", fieldtype: "HTML" },
				{ fieldname: "remarks", fieldtype: "Small Text", label: __("Manager Remarks (optional)") },
			],
			primary_action_label: __("Submit Evaluation"),
			primary_action: () => this.save(1),
			secondary_action_label: __("Save Draft"),
			secondary_action: () => this.save(0),
		});
		this.dialog.set_values({
			it_user: this.doc?.it_user,
			from_date: this.doc?.from_date || this.form.from_date,
			to_date: this.doc?.to_date || this.form.to_date,
			remarks: this.doc?.remarks,
		});
		this.render_ratings();
		this.load_facts();
		this.dialog.$wrapper.find(".modal-title").after(`<span class="kpi-score-badge"></span>`);
		this.update_score();
		this.dialog.show();
	}

	// The person's numbers for the period, so the evaluator rates with the facts in view.
	// Dates and the name change one after another, so wait a moment before asking.
	load_facts() {
		clearTimeout(this.facts_timer);
		this.facts_timer = setTimeout(() => this.fetch_facts(), 300);
	}

	fetch_facts() {
		const { it_user, from_date, to_date } = this.dialog.get_values(true) || {};
		const box = this.dialog.get_field("facts_html").$wrapper;
		if (!it_user || !from_date || !to_date || from_date > to_date) return box.empty();
		const token = (this.facts_token = (this.facts_token || 0) + 1);
		frappe.xcall(IT_API + "get_evaluation_facts", { it_user, from_date, to_date }).then((row) => {
			if (token === this.facts_token) box.html(this.facts_html(row));
		});
	}

	facts_html(r) {
		if (!r) return "";
		const item = (label, value) => `<div class="it-fact"><b>${value}</b><span>${ItUi.esc(__(label))}</span></div>`;
		const days = r.avg_days == null ? "-" : r.avg_days;
		return `<div class="it-facts">
			${item("Tickets Closed", r.tickets_closed)}${item("Tickets Open", r.tickets_open)}${item("Avg Days to Close", days)}
			${item("Tasks Done", r.tasks_done)}${item("Tasks Overdue", r.tasks_overdue)}
			${item("Assets Added", r.assets_added)}${item("SIMs Added", r.sims_added)}
		</div><div class="text-muted it-facts-note">${__("Numbers for the chosen IT user and dates.")}</div>`;
	}

	render_ratings() {
		const esc = ItUi.esc;
		const html = this.questions.map((q, i) => `
			<div class="kpi-rate-box"><div><b>${i + 1}. ${esc(q)}</b></div>
				<div class="kpi-rate-row" data-q="${i}">
					${[1, 2, 3, 4, 5].map((n) => `<button type="button" class="kpi-rate ${this.ratings[i] === n ? "on" : ""}" data-v="${n}">${n}</button>`).join("")}
				</div></div>`);
		const $html = this.dialog.get_field("ratings_html").$wrapper.html(html.join(""));
		$html.on("click", ".kpi-rate", (e) => {
			const $b = $(e.currentTarget);
			this.ratings[$b.parent().data("q")] = +$b.data("v");
			$b.siblings().removeClass("on");
			$b.addClass("on");
			this.update_score();
		});
	}

	update_score() {
		const given = this.ratings.filter(Boolean);
		const text = given.length ? (given.reduce((a, b) => a + b, 0) / given.length).toFixed(2) + "/5" : "-";
		this.dialog.$wrapper.find(".kpi-score-badge").text(`${__("Score")}: ${text}`);
	}

	save(submit) {
		const v = this.dialog.get_values();
		if (!v) return;
		const data = {
			name: this.doc?.name, it_user: v.it_user, from_date: v.from_date, to_date: v.to_date,
			overall_remarks: v.remarks,
			ratings: this.questions.map((question, i) => ({ question, rating: this.ratings[i] || "", remarks: this.doc?.ratings[i].remarks })),
		};
		frappe.xcall(IT_API + "save_evaluation", { data, submit }).then((name) => {
			this.dialog.hide();
			frappe.show_alert({ message: submit ? __("Evaluation submitted") : __("Draft saved"), indicator: "green" });
			this.on_saved(name);
		});
	}
}
