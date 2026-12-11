// My To-Do: the oldest documents a person has to deal with, each opening the document.
// The banner at the top of the page nudges when drafts have waited too long.

// key, title, colour class (see styles.css), icon path (Feather, drawn inline)
const AC_TODO_GROUPS = [
	["pending", "Old Drafts", "amber", '<path d="M12 20h9"></path><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"></path>'],
	["cancelled", "Cancelled Documents", "red", '<circle cx="12" cy="12" r="10"></circle><line x1="15" y1="9" x2="9" y2="15"></line><line x1="9" y1="9" x2="15" y2="15"></line>'],
	["no_project", "Without Project", "purple", '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path>'],
];
// Older than this many days, an item turns amber, then red.
const AC_TODO_WARN_DAYS = 14;
const AC_TODO_LATE_DAYS = 30;

class AcTodo {
	// personal() tells if the page shows one person. on_drill opens a whole list in Needs Attention.
	constructor({ parent, call, personal, on_drill }) {
		this.call = call; // (method, args) -> Promise
		this.personal = personal;
		this.$root = $(`<div class="kpi-box ac-todo" style="display:none"></div>`).appendTo(parent);
		this.$root.on("click", "[data-drill]", (e) => on_drill(AcUi.read_drill(e.currentTarget)));
	}

	load() {
		if (!this.personal()) return this.$root.hide();
		const token = (this.token = (this.token || 0) + 1);
		this.call("get_todo").then((data) => {
			if (token === this.token) this.render(data);
		});
	}

	render(data) {
		const total = AC_TODO_GROUPS.reduce((n, [key]) => n + data.groups[key].total, 0);
		const title = data.is_me ? __("My To-Do") : __("To-Do: {0}", [data.name || ""]);
		const badge = total
			? `<span class="ac-todo-total">${__("{0} to deal with", [total])}</span>`
			: `<span class="ac-todo-total ac-todo-total-ok">${__("All clear")}</span>`;
		const body = total
			? `<div class="ac-todo-grid">${AC_TODO_GROUPS.map((g) => this.group(data, g)).join("")}</div>`
			: `<div class="ac-todo-clear">${this.icon('<polyline points="20 6 9 17 4 12"></polyline>', 30)}
				<b>${__("Nothing to deal with")}</b>
				<span class="text-muted">${__("No drafts are waiting and no documents need fixing in this period.")}</span></div>`;
		this.$root.html(`<div class="kpi-box-title"><span class="ac-todo-title">${this.icon('<polyline points="9 11 12 14 22 4"></polyline><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"></path>', 18)}${AcUi.esc(title)}</span>${badge}</div>${body}`).show();
	}

	group(data, [key, label, colour, icon]) {
		const { total, rows } = data.groups[key];
		const hint = key === "pending" ? __("Not submitted for over {0} days. Oldest first.", [data.days]) : __("In the selected period. Oldest first.");
		const items = rows.map((r) => this.item(r, key)).join("") || `<div class="ac-todo-none">${this.icon('<polyline points="20 6 9 17 4 12"></polyline>', 14)}${__("None")}</div>`;
		const more = total > rows.length ? `<a class="ac-todo-more" ${AcUi.drill_attr({ tab: "attention", kind: key })}>${__("Show all {0}", [total])} &rsaquo;</a>` : "";
		return `<div class="ac-todo-group ac-todo-${colour}">
			<div class="ac-todo-head">
				<span class="ac-todo-icon">${this.icon(icon, 18)}</span>
				<span class="ac-todo-name"><b>${__(label)}</b><span class="ac-todo-hint">${AcUi.esc(hint)}</span></span>
				<span class="ac-todo-count">${total}</span>
			</div>
			<div class="ac-todo-list">${items}</div>${more}</div>`;
	}

	item(r, key) {
		const e = AcUi.esc;
		const level = r.age_days >= AC_TODO_LATE_DAYS ? "late" : r.age_days >= AC_TODO_WARN_DAYS ? "warn" : "ok";
		const age = key === "pending" ? __("{0} days old", [r.age_days]) : __("{0} days ago", [r.age_days]);
		return `<a class="ac-todo-row it-doc" data-doctype="${e(r.doctype)}" data-name="${e(r.name)}">
			<span class="ac-todo-main"><b>${e(r.name)}</b>
				<span class="text-muted">${e(__(r.doctype))}${r.title ? `, ${e(__(r.title))}` : ""}</span></span>
			<span class="ac-todo-age ac-age-${level}">${age}</span></a>`;
	}

	icon(paths, size) {
		return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${paths}</svg>`;
	}
}

// A thin warning above the tabs. It shows only when something needs doing, and a person can close it.
class AcNudge {
	constructor({ parent, on_show }) {
		this.$root = $(`<div class="ac-nudge" style="display:none"></div>`).appendTo(parent);
		this.$root.on("click", ".ac-nudge-show", on_show);
		this.$root.on("click", ".ac-nudge-x", () => this.$root.hide());
	}

	// nudges is what get_nudges returned. null or nothing waiting hides the banner.
	show(nudges) {
		if (!nudges || !nudges.drafts) return this.$root.hide();
		const text = __("You have {0} drafts waiting more than {1} days. The oldest has waited {2} days.", [nudges.drafts, nudges.days, nudges.oldest_days]);
		this.$root.html(`<span>${AcUi.esc(text)} <a class="ac-nudge-show">${__("Show them")}</a></span>
			<a class="ac-nudge-x" title="${__("Close")}">&times;</a>`).show();
	}
}
