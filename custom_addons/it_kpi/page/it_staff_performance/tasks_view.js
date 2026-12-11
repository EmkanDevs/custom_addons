// Projects & Tasks tab: IT task counts, the task list and the projects they belong to.

const IT_TASK_SCOPES = [["started", "Started in period"], ["done", "Done in period"], ["open", "Open now"], ["overdue", "Overdue"]];
const IT_TASK_KINDS = [["all", "All"], ["project", "In a project"], ["standalone", "No project"]];

class ItTasksView {
	constructor({ parent, call }) {
		this.call = call; // (method, args) -> Promise
		this.state = this.default_state();
		this.$root = $(`
			<div>
				<div class="kpi-cards"></div>
				<div class="kpi-grid-2">
					<div class="kpi-box"><div class="kpi-box-title">${__("Tasks by Status")}</div><div class="it-bars"></div></div>
					<div class="it-projects"></div>
				</div>
			</div>`).appendTo(parent);
		this.projects = new ItPagedTable({
			parent: this.$root.find(".it-projects"),
			title: __("IT Projects"),
			columns: this.project_columns(),
			searchable: true,
			fetch: (offset, limit, search) => this.call("get_project_rows", { limit, offset, search }),
		});
		this.details = new ItPagedTable({
			parent: this.$root,
			title: __("Task Details"),
			columns: this.task_columns(),
			searchable: true,
			fetch: (offset, limit, search) => this.call("get_task_rows", { ...this.state, limit, offset, search }),
		});
		this.$root.on("click", "[data-drill]", (e) => this.apply(ItUi.read_drill(e.currentTarget), true));
		// The buttons and the chip narrow the same list, so a typed search stays.
		this.$root.on("click", ".it-scope", (e) => this.apply({ ...this.state, scope: $(e.currentTarget).data("scope") }, false, true));
		this.$root.on("click", ".it-kind", (e) => this.apply({ ...this.state, kind: $(e.currentTarget).data("kind") }, false, true));
		this.$root.on("click", ".it-clear", () => this.apply({ ...this.state, status: null }, false, true));
	}

	default_state() {
		return { scope: "started", kind: "all", status: null };
	}

	// opts comes from a click on the Dashboard.
	reset(opts = {}) {
		this.state = { ...this.default_state(), ...opts };
		this.details.clear_search();
		this.projects.clear_search();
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
		this.call("get_tasks").then((data) => {
			if (token === this.token) this.render(data);
		});
		this.projects.load(0);
		this.refresh_details();
	}

	render({ cards, statuses }) {
		const days = cards.avg_days == null ? "-" : cards.avg_days;
		this.$root.find(".kpi-cards").html([
			ItUi.stat("Tasks Started", cards.started, "Planned or created in the period", "blue", { scope: "started" }),
			ItUi.stat("Tasks Done", cards.done, "Completed in the period", "green", { scope: "done" }),
			ItUi.stat("Open Now", cards.open_now, "Not completed or cancelled", "amber", { scope: "open" }),
			ItUi.stat("Overdue", cards.overdue, "Open and past the end date", "red", { scope: "overdue" }),
			ItUi.stat("Without a Project", cards.standalone, "Started in the period", "purple", { scope: "started", kind: "standalone" }),
			ItUi.stat("Avg Days to Finish", days, "For tasks done in the period", "navy", { scope: "done" }),
		].join(""));
		// The bars count tasks started in the period, so a click lists exactly those.
		this.$root.find(".it-bars").html(ItUi.bars(statuses, (status) => ({ scope: "started", status })));
		this.mark_cards();
	}

	project_columns() {
		const e = ItUi.esc;
		return [
			{ label: "Project", cell: (r) => `<a class="it-doc" data-doctype="Project" data-name="${e(r.name)}"><b>${e(r.project_name || r.name)}</b></a>` },
			{ label: "Status", cell: (r) => ItUi.pill(r.status, r.status === "Completed" ? "green" : "amber") },
			{ label: "Progress", cell: (r) => ItUi.progress(r.percent_complete) },
			{ label: "IT Tasks", num: true, cell: (r) => r.tasks },
			{ label: "Done", num: true, cell: (r) => r.done },
			{ label: "Ends", cell: (r) => ItUi.date(r.expected_end_date) },
		];
	}

	task_columns() {
		const e = ItUi.esc;
		return [
			{ label: "Task", cell: (r) => `<a class="it-doc" data-doctype="Task" data-name="${e(r.name)}"><b>${e(r.subject || r.name)}</b></a>` },
			{ label: "Company", show: () => ItFilters.company_scope !== "CPC", cell: (r) => e(r.company || "CPC") },
			{ label: "Project", cell: (r) => e(r.project || __("No project")) },
			{ label: "Assigned To", cell: (r) => ItUi.people(r.assignees) },
			{ label: "Status", cell: (r) => ItUi.pill(r.overdue ? "Overdue" : r.status, this.status_colour(r)) },
			{ label: "Priority", cell: (r) => e(__(r.priority || "-")) },
			{ label: "Progress", cell: (r) => ItUi.progress(r.progress) },
			{ label: "From", cell: (r) => ItUi.date(r.start_on) },
			{ label: "To", cell: (r) => ItUi.date(r.exp_end_date) },
			{ label: "Done On", cell: (r) => ItUi.date(r.done_on) },
		];
	}

	status_colour(row) {
		if (row.overdue) return "red";
		return row.status === "Completed" ? "green" : "amber";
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
			d.scope === s.scope && (d.kind || "all") === s.kind && !s.status);
	}

	actions_html() {
		const s = this.state;
		const group = (items, current, cls, attr) => items.map(([key, label]) =>
			`<a class="${cls} btn btn-xs ${current === key ? "btn-primary" : "btn-default"}" data-${attr}="${key}">${__(label)}</a>`
		).join(" ");
		const chip = s.status ? `<a class="it-clear" style="margin-right:8px">${__("Status")}: ${ItUi.esc(__(s.status))} &times;</a>` : "";
		return `<span style="float:right">${chip}${group(IT_TASK_KINDS, s.kind, "it-kind", "kind")}
			&nbsp;|&nbsp; ${group(IT_TASK_SCOPES, s.scope, "it-scope", "scope")}</span>`;
	}
}
