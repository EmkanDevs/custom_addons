// Performance Report tab: one row per IT user.
// A name narrows the whole page to that person. A number opens the records behind it.

class ItPerformance {
	// on_drill({tab, scope, user}) opens the records behind a number.
	constructor({ parent, fetch, fetch_team, on_pick_user, on_drill }) {
		this.fetch = fetch; // () -> Promise<staff rows>
		this.fetch_team = fetch_team; // () -> Promise<team average or null>, asked for when one person is shown
		this.on_pick_user = on_pick_user;
		this.on_drill = on_drill;
		this.$root = $(`
			<div class="kpi-box">
				<div class="kpi-box-title">${__("IT Staff Performance Report")}</div>
				<div class="kpi-scroll it-staff"></div>
			</div>`).appendTo(parent);
		this.$root.on("click", ".it-pick", (e) => this.on_pick_user($(e.currentTarget).data("user")));
		this.$root.on("click", "[data-drill]", (e) => this.on_drill(ItUi.read_drill(e.currentTarget)));
	}

	reset() {
		this.load();
	}

	load() {
		const token = (this.token = (this.token || 0) + 1);
		Promise.all([this.fetch(), this.fetch_team()]).then(([staff, team]) => {
			if (token === this.token) this.render(staff, team && team.available ? team : null);
		});
	}

	render(staff, team) {
		const head = [["IT User"], ["Tickets Assigned", true, "Tickets raised in the period and assigned to the person."],
			["Tickets Closed", true, "Assigned tickets closed in the period."], ["Tickets Open", true, "Assigned tickets still open now."],
			["Avg Days to Close", true, "Average days from raised to closed, for tickets closed in the period."],
			["Tasks Assigned", true, "Tasks planned or created in the period and assigned to the person."],
			["Tasks Done", true, "Assigned tasks completed in the period."], ["Tasks Overdue", true, "Open assigned tasks past their end date."],
			["Assets Added", true, "IT assets added in the period. CPC only."], ["SIMs Added", true, "SIMs added in the period."],
			["Places", false, "Locations of what the person added, and the projects they worked on."],
			["Evaluation Score", false, "Average of submitted evaluations that overlap the period."]];
		const body = staff.map((r) => this.row(r));
		const sum = (key) => staff.reduce((n, r) => n + r[key], 0);
		if (body.length > 1) {
			body.push(`<tr class="kpi-total"><td>${__("Total")}</td><td class="num">${sum("tickets_assigned")}</td>
				<td class="num">${sum("tickets_closed")}</td><td class="num">${sum("tickets_open")}</td><td></td>
				<td class="num">${sum("tasks_assigned")}</td><td class="num">${sum("tasks_done")}</td><td class="num">${sum("tasks_overdue")}</td>
				<td class="num">${sum("assets_added")}</td><td class="num">${sum("sims_added")}</td><td></td><td></td></tr>`);
		}
		else if (body.length && team) body.push(this.team_row(team));
		this.$root.find(".it-staff").html(ItUi.table(head, body));
	}

	// Under a single person: what the average team member has. Same columns, so the two compare at a glance.
	team_row(team) {
		const c = (key) => `<td class="num">${team[key] == null ? "-" : team[key]}</td>`;
		const tip = __("Average per team member ({0} people), same period and filters.", [team.size]);
		return `<tr class="it-team-row" title="${ItUi.esc(tip)}"><td>${__("Team average")}</td>
			${c("tickets_assigned")}${c("tickets_closed")}${c("tickets_open")}${c("avg_days")}
			${c("tasks_assigned")}${c("tasks_done")}${c("tasks_overdue")}${c("assets_added")}${c("sims_added")}<td></td><td></td></tr>`;
	}

	row(r) {
		const num = (value, tab, scope) => `<td class="num">${ItUi.link(value, { tab, scope, user: r.user })}</td>`;
		return `<tr>
			<td><a class="it-pick kpi-strong it-person" data-user="${ItUi.esc(r.user)}">${ItUi.avatar(r.full_name)}${ItUi.esc(r.full_name)}</a></td>
			${num(r.tickets_assigned, "tickets", "raised")}${num(r.tickets_closed, "tickets", "closed")}${num(r.tickets_open, "tickets", "open")}
			<td class="num">${r.avg_days == null ? "-" : r.avg_days}</td>
			${num(r.tasks_assigned, "tasks", "started")}${num(r.tasks_done, "tasks", "done")}${num(r.tasks_overdue, "tasks", "overdue")}
			${num(r.assets_added, "assets", "added")}${num(r.sims_added, "sims", "added")}
			<td class="kpi-places">${ItUi.places(r.places)}</td>
			<td><a class="it-drill" ${ItUi.drill_attr({ tab: "evaluations", user: r.user })}>${ItUi.score(r.eval_score)}</a></td>
		</tr>`;
	}
}
