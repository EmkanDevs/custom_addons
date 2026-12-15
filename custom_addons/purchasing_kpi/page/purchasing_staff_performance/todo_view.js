// My To-Do: the oldest documents a person has to deal with, each opening the document.
// The banner at the top of the page nudges when drafts have waited too long.

// key, title, colour class (see styles.css), icon path (Feather, drawn inline)
const PU_TODO_GROUPS = [
	["mr_no_po", "Requests Without PO", "red", '<path d="M6 2L3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z"></path><line x1="3" y1="6" x2="21" y2="6"></line><path d="M16 10a4 4 0 0 1-8 0"></path>'],
	["waiting", "Waiting For Action", "amber", '<path d="M12 20h9"></path><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"></path>', "pending"],
	["fixes", "Records To Fix", "purple", '<circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line>', "accuracy"],
];
// These kinds wait for something, so their age reads "days old". The others read "days ago".
const PU_TODO_WAITING = ["mr_no_po", "waiting"];
// Older than this many days, an item turns amber, then red.
const PU_TODO_WARN_DAYS = 14;
const PU_TODO_LATE_DAYS = 30;

class PuTodo {
	// personal() tells if the page shows one person. on_drill opens a whole list in Needs Attention.
	constructor({ parent, call, personal, on_drill }) {
		this.call = call; // (method, args) -> Promise
		this.personal = personal;
		this.$root = $(`<div class="kpi-box pu-todo" style="display:none"></div>`).appendTo(parent);
		this.$root.on("click", "[data-drill]", (e) => on_drill(PuUi.read_drill(e.currentTarget)));
	}

	load() {
		if (!this.personal()) return this.$root.hide();
		const token = (this.token = (this.token || 0) + 1);
		this.call("get_todo").then((data) => {
			if (token === this.token) this.render(data);
		});
	}

	render(data) {
		const total = PU_TODO_GROUPS.reduce((n, [key]) => n + data.groups[key].total, 0);
		const title = data.is_me ? __("My To-Do") : __("To-Do: {0}", [data.name || ""]);
		const badge = total
			? `<span class="pu-todo-total">${__("{0} to deal with", [total])}</span>`
			: `<span class="pu-todo-total pu-todo-total-ok">${__("All clear")}</span>`;
		const body = total
			? `<div class="pu-todo-grid">${PU_TODO_GROUPS.map((g) => this.group(data, g)).join("")}</div>`
			: `<div class="pu-todo-clear">${this.icon('<polyline points="20 6 9 17 4 12"></polyline>', 30)}
				<b>${__("Nothing to deal with")}</b>
				<span class="text-muted">${__("Nothing is waiting and no documents need fixing in this period.")}</span></div>`;
		this.$root.html(`<div class="kpi-box-title"><span class="pu-todo-title">${this.icon('<polyline points="9 11 12 14 22 4"></polyline><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"></path>', 18)}${PuUi.esc(title)}</span>${badge}</div>${body}`).show();
	}

	group(data, [key, label, colour, icon, drill_kind]) {
		const { total, rows } = data.groups[key];
		const hint = PU_TODO_WAITING.includes(key) ? __("Waiting for over {0} days. Oldest first.", [data.days]) : __("In the selected period. Oldest first.");
		const items = rows.map((r) => this.item(r, key)).join("") || `<div class="pu-todo-none">${this.icon('<polyline points="20 6 9 17 4 12"></polyline>', 14)}${__("None")}</div>`;
		const more = total > rows.length ? `<a class="pu-todo-more" ${PuUi.drill_attr({ tab: "attention", kind: drill_kind || key })}>${__("Show all {0}", [total])} &rsaquo;</a>` : "";
		return `<div class="pu-todo-group pu-todo-${colour}">
			<div class="pu-todo-head">
				<span class="pu-todo-icon">${this.icon(icon, 18)}</span>
				<span class="pu-todo-name"><b>${__(label)}</b><span class="pu-todo-hint">${PuUi.esc(hint)}</span></span>
				<span class="pu-todo-count">${total}</span>
			</div>
			<div class="pu-todo-list">${items}</div>${more}</div>`;
	}

	item(r, key) {
		const e = PuUi.esc;
		const level = r.age_days >= PU_TODO_LATE_DAYS ? "late" : r.age_days >= PU_TODO_WARN_DAYS ? "warn" : "ok";
		const age = r.kind === "late_po" ? __("{0} days late", [r.age_days])
			: PU_TODO_WAITING.includes(key) ? __("{0} days old", [r.age_days]) : __("{0} days ago", [r.age_days]);
		return `<a class="pu-todo-row it-doc" data-doctype="${e(r.doctype)}" data-name="${e(r.name)}">
			<span class="pu-todo-main"><b>${e(r.name)}</b>
				<span class="text-muted">${e(__(r.doctype))}${r.title ? `, ${e(__(r.title))}` : ""}</span></span>
			<span class="pu-todo-age pu-age-${level}">${age}</span></a>`;
	}

	icon(paths, size) {
		return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${paths}</svg>`;
	}
}

// A thin warning above the tabs. It shows only when something needs doing, and a person can close it.
class PuNudge {
	constructor({ parent, on_show }) {
		this.$root = $(`<div class="pu-nudge" style="display:none"></div>`).appendTo(parent);
		this.$root.on("click", ".pu-nudge-show", on_show);
		this.$root.on("click", ".pu-nudge-x", () => this.$root.hide());
	}

	// nudges is what get_nudges returned. null or nothing waiting hides the banner.
	show(nudges) {
		if (!nudges || !nudges.drafts) return this.$root.hide();
		const text = __("You have {0} items waiting more than {1} days. The oldest has waited {2} days.", [nudges.drafts, nudges.days, nudges.oldest_days]);
		this.$root.html(`<span>${PuUi.esc(text)} <a class="pu-nudge-show">${__("Show them")}</a></span>
			<a class="pu-nudge-x" title="${__("Close")}">&times;</a>`).show();
	}
}
