// Evaluations tab: period summary on top, list on the left, detail on the right (spec 6.6).

class KpiEvaluations {
	constructor({ parent, call, fetch, can_evaluate, on_new, on_edit }) {
		this.call = call; // (method, args) -> Promise
		this.fetch = fetch; // (search) -> Promise<{rows, total}>
		this.can_evaluate = can_evaluate;
		this.on_edit = on_edit;
		this.esc = frappe.utils.escape_html;
		this.$root = $(`
			<div>
				<div class="kpi-grid-2">
					<div class="kpi-box"><div class="kpi-box-title">${__("Score by Storekeeper")}</div><div class="kpi-scroll kpi-eval-users"></div><div class="kpi-users-pager"></div></div>
					<div class="kpi-box"><div class="kpi-box-title">${__("Average by Question")}</div><div class="kpi-scroll kpi-eval-questions"></div></div>
				</div>
				<div class="kpi-box"><div class="kpi-box-title">${__("Score History")}</div><div class="kpi-scroll kpi-eval-history"></div><div class="kpi-history-pager"></div></div>
				<div class="kpi-eval">
					<div class="kpi-box kpi-eval-list">
						<div class="kpi-box-title">
							<span>${__("Evaluations")}</span>
							${can_evaluate ? `<button type="button" class="btn btn-primary btn-xs kpi-eval-new">+ ${__("New")}</button>` : ""}
						</div>
						<div class="kpi-eval-search"><input type="search" class="form-control input-sm kpi-eval-search-input" placeholder="${__("Search by name, ID or warehouse")}" autocomplete="off"></div>
						<div class="kpi-eval-items"></div>
						<div class="kpi-eval-more text-muted"></div>
					</div>
					<div class="kpi-box kpi-eval-detail"></div>
				</div>
			</div>`).appendTo(parent);
		this.history = new KpiScoreHistory({ el: this.$root.find(".kpi-eval-history")[0] });
		this.users_pager = new KpiPager({ parent: this.$root.find(".kpi-users-pager"), on_change: () => this.load_summary() });
		this.history_pager = new KpiPager({ parent: this.$root.find(".kpi-history-pager"), on_change: () => this.load_history() });
		this.$root.find(".kpi-eval-new").on("click", on_new);
		this.$root.on("input", ".kpi-eval-search-input", frappe.utils.debounce(() => this.load(), 300));
		this.$root.on("click", ".kpi-eval-item", (e) => this.select($(e.currentTarget).data("name")));
		this.$root.on("click", ".kpi-eval-edit", () => this.on_edit(this.current));
	}

	set_can_evaluate(value) {
		this.can_evaluate = value;
		this.$root.find(".kpi-eval-new").toggle(value);
	}

	// A new filter starts both lists on their first page.
	reset() {
		this.users_pager.reset();
		this.history_pager.reset();
		this.load();
	}

	load_summary() {
		const token = (this.summary_token = (this.summary_token || 0) + 1);
		this.call("get_evaluation_summary", this.users_pager.state()).then((data) => {
			if (token !== this.summary_token) return;
			this.render_summary(data);
			this.users_pager.render(data.total);
		});
	}

	load_history() {
		const token = (this.history_token = (this.history_token || 0) + 1);
		this.call("get_evaluation_history", this.history_pager.state()).then((data) => {
			if (token !== this.history_token) return;
			this.history.render(data.rows, data.total);
			this.history_pager.render(data.total);
		});
	}

	load(select_name) {
		const token = (this.token = (this.token || 0) + 1);
		this.load_summary();
		this.load_history();
		this.fetch(this.search_text()).then(({ rows: list, total }) => {
			if (token !== this.token) return;
			this.render_list(list, total);
			const first = list.find((e) => e.name === (select_name || this.selected)) || list[0];
			if (first) this.select(first.name);
			else this.$root.find(".kpi-eval-detail").html(this.empty());
		});
	}

	render_summary({ users, questions }) {
		const user_rows = users.map((u) => `
			<tr><td class="kpi-strong">${KpiUi.person(u.full_name)}</td><td class="num">${u.evaluations}</td>
			<td>${KpiUi.score(u.avg_score)}</td><td class="num">${u.avg_percent}%</td></tr>`);
		this.$root.find(".kpi-eval-users").html(
			KpiUi.table([["Storekeeper"], ["Evaluations", true], ["Average Score"], ["Percent", true]], user_rows)
		);
		const question_rows = questions.map((q) => `
			<tr><td>${KpiUi.esc(q.question)}</td><td class="num"><b>${q.avg_rating.toFixed(2)}/5</b></td></tr>`);
		this.$root.find(".kpi-eval-questions").html(KpiUi.table([["Question"], ["Average", true]], question_rows));
	}

	search_text() {
		return (this.$root.find(".kpi-eval-search-input").val() || "").trim();
	}

	render_list(list, total) {
		const html = list.map((e) => `
			<div class="kpi-eval-item" data-name="${this.esc(e.name)}">
				<b>${this.esc(e.storekeeper_name || e.storekeeper)}</b>
				<div class="text-muted">${this.esc(e.warehouse)}, ${this.period(e)}</div>
				<div>${this.pill(e.docstatus)} ${e.docstatus === 1 ? `<b class="kpi-eval-score">${e.overall_score.toFixed(2)}/5</b>` : ""}</div>
			</div>`);
		this.$root.find(".kpi-eval-items").html(html.join("") || this.empty());
		const hidden = total > list.length;
		this.$root.find(".kpi-eval-more").toggle(hidden).text(
			hidden ? __("Showing {0} of {1}. Search to find more.", [list.length, total]) : ""
		);
	}

	select(name) {
		this.selected = name;
		this.$root.find(".kpi-eval-item").removeClass("active").filter(`[data-name="${CSS.escape(name)}"]`).addClass("active");
		frappe.xcall(KPI_API + "get_evaluation", { name }).then((doc) => {
			if (doc.name !== this.selected) return;
			this.current = doc;
			this.render_detail(doc);
		});
	}

	render_detail(d) {
		const score = d.complete ? `${d.overall_score.toFixed(2)}/5` : __("Incomplete");
		const card = (label, value) => `<div class="kpi-eval-card"><div class="kpi-eval-label">${__(label)}</div><b>${this.esc(value)}</b></div>`;
		const rows = d.ratings.map((r, i) => `
			<div class="kpi-eval-q"><span>${i + 1}. ${this.esc(r.question)}</span>
				<span class="kpi-dots">${this.dots(r.rating)}</span></div>`);
		this.$root.find(".kpi-eval-detail").html(`
			<div class="kpi-eval-head"><div><b class="kpi-eval-title">${this.esc(d.storekeeper_name)}, ${this.esc(d.name)}</b>
				<div class="text-muted">${__("Evaluated by")} ${this.esc(d.evaluated_by || "")}</div></div>${this.pill(d.docstatus)}</div>
			<div class="kpi-eval-body">
				<div class="kpi-eval-cards">${card("Warehouse", d.warehouse)}${card("Period", this.period(d))}${card("Overall Score", score)}${card("Status", d.docstatus ? "Submitted" : "Draft")}</div>
				${rows.join("")}
				<div class="kpi-eval-q kpi-eval-remarks"><div><b>${__("Manager Remarks")}</b>
					<div class="text-muted">${this.esc(d.remarks || (d.docstatus ? __("No remarks.") : __("Draft evaluation in progress.")))}</div></div></div>
				${d.can_edit && this.can_evaluate ? `<div class="kpi-eval-actions"><button class="btn btn-primary kpi-eval-edit">${__("Edit and Submit")}</button></div>` : ""}
			</div>`);
	}

	// Filled up to the chosen rating, like the prototype.
	dots(rating) {
		return [1, 2, 3, 4, 5].map((n) => `<span class="kpi-dot ${n <= rating ? "on" : ""}">${n}</span>`).join("");
	}

	pill(docstatus) {
		return docstatus === 1
			? `<span class="kpi-pill kpi-pill-green">${__("Submitted")}</span>`
			: `<span class="kpi-pill kpi-pill-amber">${__("Draft")}</span>`;
	}

	period(e) {
		const f = (d) => moment(d).format("DD MMM YYYY");
		return `${f(e.from_date)} ${__("to")} ${f(e.to_date)}`;
	}

	empty() {
		return `<div class="kpi-empty">${__("No evaluations for these filters")}</div>`;
	}
}
