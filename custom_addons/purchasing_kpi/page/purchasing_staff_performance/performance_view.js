// Performance Report tab: one row per buyer.
// A name narrows the whole page to that person. A number opens the records behind it.

class PuPerformance {
	// on_drill({kind, user}) opens the records behind a number. {tab: "evaluations", user} opens that person's evaluations.
	constructor({ parent, fetch, fetch_team, sources, on_pick_user, on_drill }) {
		this.fetch = fetch; // () -> Promise<staff rows>
		this.fetch_team = fetch_team; // () -> Promise<team average or null>, asked for when one person is shown
		this.on_pick_user = on_pick_user;
		this.on_drill = on_drill;
		this.sources = sources; // [{key, title}] from the page context
		this.$root = $(`
			<div class="kpi-box">
				<div class="kpi-box-title">${__("Purchasing Staff Performance Report")}</div>
				<div class="kpi-scroll it-staff"></div>
			</div>`).appendTo(parent);
		this.$root.on("click", ".it-pick", (e) => this.on_pick_user($(e.currentTarget).data("user")));
		this.$root.on("click", "[data-drill]", (e) => this.on_drill(PuUi.read_drill(e.currentTarget)));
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
		const head = [
			["Buyer"], ...this.sources.map((s) => [s.title, true]),
			["Total Documents", true, "Documents posted in the period, all types. Material Requests are not counted, they are not tied to a buyer. Cancelled ones are not counted."],
			["Drafts", true, "Documents posted in the period that are not submitted yet."],
			["Cancelled", true, "Documents posted in the period and then cancelled. Click to see them."],
			["No Project", true, "Documents posted in the period with no project on them. Click to see them."],
			["Avg Days to Submit", true, "Average time from creation to the last save of submitted documents. Frappe keeps no submit time, so a later edit makes it longer."],
			["Evaluation Score", false, "Average of the submitted evaluations that overlap the period, out of 5."],
		];
		const body = staff.map((r) => this.row(r));
		if (body.length > 1) body.push(this.total_row(staff));
		else if (body.length && team) body.push(this.team_row(team));
		this.$root.find(".it-staff").html(PuUi.table(head, body));
	}

	// A document type cell: the count opens its records, the amount sits under it.
	cell(user, source, data) {
		if (!source.attributed) return `<td class="num text-muted" title="${__("Raised by other departments, so not tied to a buyer.")}">-</td>`;
		const link = PuUi.link(data.docs, { kind: source.key, user });
		return `<td class="num">${link}<div class="text-muted pu-sub">${this.sub(source, data)}</div></td>`;
	}

	// Under a count: the amount if the type has one, else its quantity.
	sub(source, data) {
		return source.amount_label ? PuUi.money(data.amount, 0) : source.qty_label ? `${data.qty.toLocaleString()} ${__(source.qty_label)}` : "";
	}

	row(r) {
		const cells = this.sources.map((s) => this.cell(r.user, s, r.types[s.key])).join("");
		return `<tr>
			<td><a class="it-pick kpi-strong it-person" data-user="${PuUi.esc(r.user)}">${PuUi.avatar(r.full_name)}${PuUi.esc(r.full_name)}</a></td>
			${cells}<td class="num"><b>${r.total_docs}</b></td><td class="num">${r.total_drafts || `<span class="text-muted">0</span>`}</td>
			<td class="num">${this.issue(r, "cancelled")}</td><td class="num">${this.issue(r, "no_project")}</td>
			<td class="num">${r.avg_days == null ? `<span class="text-muted">-</span>` : r.avg_days}</td>
			<td><a class="it-drill" ${PuUi.drill_attr({ tab: "evaluations", user: r.user })}>${PuUi.score(r.eval_score)}</a></td>
		</tr>`;
	}

	// Under a single person: what the average team member has. Shown with the same columns, so the two compare at a glance.
	team_row(team) {
		const cells = this.sources.map((s) => (s.attributed ? `<td class="num">${team.types[s.key].docs}<div class="pu-sub">${this.sub(s, team.types[s.key])}</div></td>` : `<td class="num">-</td>`)).join("");
		const tip = __("Average per team member ({0} people), same period and project.", [team.size]);
		return `<tr class="pu-team-row" title="${PuUi.esc(tip)}"><td>${__("Team average")}</td>${cells}
			<td class="num">${team.total_docs}</td><td class="num">${team.total_drafts}</td><td class="num">${team.cancelled}</td>
			<td class="num">${team.no_project}</td><td></td><td></td></tr>`;
	}

	// A count of problem documents opens them in Needs Attention. Zero stays plain.
	issue(r, kind) {
		return r[kind] ? PuUi.link(r[kind], { tab: "attention", kind, user: r.user }) : `<span class="text-muted">0</span>`;
	}

	total_row(staff) {
		const sum = (get) => staff.reduce((n, r) => n + get(r), 0);
		const cells = this.sources.map((s) => {
			if (!s.attributed) return `<td class="num">-</td>`;
			const total = { amount: sum((r) => r.types[s.key].amount), qty: sum((r) => r.types[s.key].qty) };
			return `<td class="num">${sum((r) => r.types[s.key].docs)}<div class="pu-sub">${this.sub(s, total)}</div></td>`;
		}).join("");
		return `<tr class="kpi-total"><td>${__("Total")}</td>${cells}
			<td class="num">${sum((r) => r.total_docs)}</td><td class="num">${sum((r) => r.total_drafts)}</td>
			<td class="num">${sum((r) => r.cancelled)}</td><td class="num">${sum((r) => r.no_project)}</td><td></td><td></td></tr>`;
	}
}
