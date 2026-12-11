// My To-Do: the oldest tickets and tasks a person has to deal with, each opening the record.
// The banner at the top of the page nudges when something is late, and a person can close it.

// key, title, colour class (see styles.css), icon path (Feather, drawn inline)
const IT_TODO_GROUPS = [
	["tickets", "Tickets", "amber", '<path d="M15 5v2"></path><path d="M15 11v2"></path><path d="M15 17v2"></path><path d="M5 5h14a2 2 0 0 1 2 2v3a2 2 0 0 0 0 4v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-3a2 2 0 0 0 0-4V7a2 2 0 0 1 2-2z"></path>'],
	["tasks", "Overdue Tasks", "red", '<circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline>'],
	["stock", "SIMs and Assets", "purple", '<rect x="5" y="2" width="14" height="20" rx="2" ry="2"></rect><line x1="12" y1="18" x2="12.01" y2="18"></line>'],
];
// Older than this many days, an item turns amber, then red.
const IT_TODO_WARN_DAYS = 14;
const IT_TODO_LATE_DAYS = 30;

class ItTodo {
	// personal() tells if the page shows one person. on_drill opens a whole list in Needs Attention.
	constructor({ parent, call, personal, on_drill }) {
		this.call = call; // (method, args) -> Promise
		this.personal = personal;
		this.$root = $(`<div class="kpi-box it-todo" style="display:none"></div>`).appendTo(parent);
		this.$root.on("click", "[data-drill]", (e) => on_drill(ItUi.read_drill(e.currentTarget)));
	}

	load() {
		if (!this.personal()) return this.$root.hide();
		const token = (this.token = (this.token || 0) + 1);
		this.call("get_todo").then((data) => {
			if (token === this.token) this.render(data);
		});
	}

	render(data) {
		const total = IT_TODO_GROUPS.reduce((n, [key]) => n + data.groups[key].total, 0);
		const title = data.is_me ? __("My To-Do") : __("To-Do: {0}", [data.name || ""]);
		const badge = total
			? `<span class="it-todo-total">${__("{0} to deal with", [total])}</span>`
			: `<span class="it-todo-total it-todo-total-ok">${__("All clear")}</span>`;
		const body = total
			? `<div class="it-todo-grid">${IT_TODO_GROUPS.map((g) => this.group(data, g)).join("")}</div>`
			: `<div class="it-todo-clear">${this.icon('<polyline points="20 6 9 17 4 12"></polyline>', 30)}
				<b>${__("Nothing to deal with")}</b>
				<span class="text-muted">${__("No tickets or tasks are late.")}</span></div>`;
		this.$root.html(`<div class="kpi-box-title"><span class="it-todo-title">${this.icon('<polyline points="9 11 12 14 22 4"></polyline><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"></path>', 18)}${ItUi.esc(title)}</span>${badge}</div>${body}`).show();
	}

	group(data, [key, label, colour, icon]) {
		const { total, rows, kind } = data.groups[key];
		const hints = {
			tickets: __("Open over {0} days, reopened, or closed without a date. Oldest first.", [data.days]),
			tasks: __("Open and past the end date. Oldest first."),
			stock: __("Created by this person: SIM requests waiting, SIMs and assets with no holder. Oldest first."),
		};
		const hint = hints[key];
		const items = rows.map((r) => this.item(r, key)).join("") || `<div class="it-todo-none">${this.icon('<polyline points="20 6 9 17 4 12"></polyline>', 14)}${__("None")}</div>`;
		const more = total > rows.length ? `<a class="it-todo-more" ${ItUi.drill_attr({ tab: "attention", kind })}>${__("Show all {0}", [total])} &rsaquo;</a>` : "";
		return `<div class="it-todo-group it-todo-${colour}">
			<div class="it-todo-head">
				<span class="it-todo-icon">${this.icon(icon, 18)}</span>
				<span class="it-todo-name"><b>${__(label)}</b><span class="it-todo-hint">${ItUi.esc(hint)}</span></span>
				<span class="it-todo-count">${total}</span>
			</div>
			<div class="it-todo-list">${items}</div>${more}</div>`;
	}

	item(r, key) {
		const e = ItUi.esc;
		const level = r.age_days >= IT_TODO_LATE_DAYS ? "late" : r.age_days >= IT_TODO_WARN_DAYS ? "warn" : "ok";
		const age = __("{0} days old", [r.age_days]);
		return `<a class="it-todo-row it-doc" data-doctype="${e(r.doctype)}" data-name="${e(r.name)}">
			<span class="it-todo-main"><b>${e(r.name)}</b>
				<span class="text-muted">${e(__(r.label))}${r.title ? `, ${e(r.title)}` : ""}</span></span>
			<span class="it-todo-age it-age-${level}">${age}</span></a>`;
	}

	icon(paths, size) {
		return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${paths}</svg>`;
	}
}

// A thin warning above the tabs. It shows only when something is late.
class ItNudge {
	constructor({ parent, on_show }) {
		this.$root = $(`<div class="it-nudge" style="display:none"></div>`).appendTo(parent);
		this.$root.on("click", ".it-nudge-show", on_show);
		this.$root.on("click", ".it-nudge-x", () => this.$root.hide());
	}

	// nudges is what get_nudges returned. null or nothing late hides the banner.
	show(nudges) {
		if (!nudges || !(nudges.aged || nudges.overdue)) return this.$root.hide();
		const parts = [];
		if (nudges.aged) parts.push(__("{0} tickets open for over {1} days", [nudges.aged, nudges.days]));
		if (nudges.overdue) parts.push(__("{0} tasks overdue", [nudges.overdue]));
		const text = __("You have {0}. The oldest has waited {1} days.", [parts.join(__(" and ")), nudges.oldest_days]);
		this.$root.html(`<span>${ItUi.esc(text)} <a class="it-nudge-show">${__("Show them")}</a></span>
			<a class="it-nudge-x" title="${__("Close")}">&times;</a>`).show();
	}
}
