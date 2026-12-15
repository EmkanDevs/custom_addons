// Shared UI parts. Styles come from the warehouse kpi-* and IT it-* classes (see the main file).

class PuUi {
	static currency = null; // set by the page from the server

	static esc(value) {
		return frappe.utils.escape_html(value == null ? "" : String(value));
	}

	static money(value, decimals = 2) {
		return format_currency(value || 0, PuUi.currency, decimals);
	}

	// An empty box says what is missing and what to try. The reset link only shows while a filter is set.
	static empty(title = "No data for these filters", hint = "Try a wider period, or clear the filters.",
		action = `<a class="it-empty-reset">${__("Clear filters")}</a>`) {
		return `<div class="kpi-empty it-empty">
			<svg class="it-empty-icon" width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor"
				stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
				<path d="M22 12h-6l-2 3h-4l-2-3H2"></path>
				<path d="M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"></path>
			</svg>
			<div class="it-empty-title">${PuUi.esc(__(title))}</div>
			<div class="it-empty-hint">${PuUi.esc(__(hint))}</div>
			${action}
		</div>`;
	}

	// Grey boxes in the shape of cards, shown until the first data arrives.
	static skeleton(count) {
		return Array.from({ length: count }, () => `<div class="pu-skel"><i></i><i></i><i></i></div>`).join("");
	}

	// A summary card. `colour` is one of navy, blue, green, amber, purple, red, teal.
	// `sub` is shown as it is, so the caller translates it. `drill` is optional: where a click should go.
	static stat(title, value, sub, colour, drill, icon = "doc", extra = "") {
		return `
			<div class="kpi-stat kpi-${colour}" ${PuUi.drill_attr(drill)}>
				<span class="it-card-icon">${PuUi.icon(icon)}</span>
				<div class="kpi-stat-title">${PuUi.esc(__(title))}</div>
				<div class="kpi-stat-value">${typeof value === "number" ? value.toLocaleString() : PuUi.esc(value)}</div>
				<div class="kpi-stat-sub">${PuUi.esc(sub)}</div>${extra}
			</div>`;
	}

	// A small arrow against the previous period. Nothing to compare with shows no arrow.
	static change(now, before, tip) {
		if (!before && !now) return "";
		if (!before) return `<span class="pu-change pu-new" title="${PuUi.esc(tip)}">${__("New")}</span>`;
		const pct = Math.round(((now - before) / before) * 100);
		const dir = pct > 0 ? "up" : pct < 0 ? "down" : "flat";
		const mark = { up: "\u25B2", down: "\u25BC", flat: "=" }[dir];
		return `<span class="pu-change pu-${dir}" title="${PuUi.esc(tip)}">${mark} ${Math.abs(pct)}%</span>`;
	}

	// Feather icons, drawn inline so nothing is downloaded.
	static icon(kind) {
		const paths = {
			doc: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line>',
			check: '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline>',
			clock: '<circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline>',
			alert: '<circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line>',
			money: '<line x1="12" y1="1" x2="12" y2="23"></line><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"></path>',
		};
		return `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
			stroke-linecap="round" stroke-linejoin="round">${paths[kind]}</svg>`;
	}

	// ---- people: a coloured circle with initials, then the name

	static avatar(name) {
		const words = String(name).replace(/\s+/g, " ").trim().split(" ");
		const initials = ((words[0] || "")[0] || "") + ((words.length > 1 ? words[words.length - 1][0] : "") || "");
		let hash = 0;
		for (const ch of String(name)) hash = (hash * 31 + ch.charCodeAt(0)) % 360;
		return `<span class="it-avatar" style="background:hsl(${hash}, 52%, 44%)">${PuUi.esc(initials.toUpperCase())}</span>`;
	}

	// One person, or a list of names. Empty shows a dash.
	static people(text) {
		const names = String(text || "").split(",").map((n) => n.trim()).filter(Boolean);
		if (!names.length) return `<span class="text-muted">-</span>`;
		return names.map((n) => `<span class="it-person">${PuUi.avatar(n)}${PuUi.esc(n)}</span>`).join(" ");
	}

	// Clickable things carry their target as JSON in data-drill. Read it back with PuUi.read_drill.
	static drill_attr(drill) {
		return drill ? `data-drill="${PuUi.esc(JSON.stringify(drill))}"` : "";
	}

	static read_drill(element) {
		return JSON.parse($(element).attr("data-drill"));
	}

	// A number that opens its records when clicked. Zero stays plain text.
	static link(value, drill) {
		if (!value) return `<span class="text-muted">${value ?? 0}</span>`;
		return `<a class="it-drill" ${PuUi.drill_attr(drill)}>${value}</a>`;
	}

	// Progress bar with the score as x/5.
	static score(value) {
		if (value == null) return `<span class="text-muted">-</span>`;
		const band = value >= 4 ? "good" : value >= 3 ? "mid" : "low";
		return `<span class="kpi-score it-score-${band}"><span class="kpi-score-bar"><span style="width:${Math.round((value / 5) * 100)}%"></span></span>
			<b>${value.toFixed(2)}/5</b></span>`;
	}

	// Horizontal bars. `rows` is [[label, count, colour?], ...]. `drill_for(label)` gives what a click opens.
	static bars(rows, drill_for) {
		const max = Math.max(1, ...rows.map((r) => r[1]));
		return rows.map(([label, count, colour]) => `
			<div class="kpi-bar-row" ${drill_for ? PuUi.drill_attr(drill_for(label)) : ""}>
				<span class="kpi-bar-label">${PuUi.esc(__(label))}</span>
				<span class="kpi-bar-track"><span class="kpi-bar-fill ${colour ? `it-fill-${colour}` : ""}" style="width:${(count / max) * 100}%"></span></span>
				<b class="kpi-bar-count">${count}</b>
			</div>`).join("") || PuUi.empty();
	}

	// Outline the cards whose drill matches what the list below shows.
	static mark_active($scope, matches) {
		$scope.find(".kpi-stat[data-drill]").each((_, el) => {
			$(el).toggleClass("it-active", matches(PuUi.read_drill(el)));
		});
	}

	// Cards count up from zero. Skipped for people who ask for less motion, and for text such as amounts.
	static count_up(card) {
		const el = card.querySelector(".kpi-stat-value");
		if (!el || el.dataset.counted) return;
		el.dataset.counted = "1";
		const text = el.textContent.trim();
		const target = parseFloat(text.replace(/,/g, ""));
		if (!/^[\d,]+$/.test(text) || !isFinite(target) || target === 0 || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
		const started = performance.now();
		const step = (now) => {
			const t = Math.min(1, (now - started) / 650);
			el.textContent = Math.round(target * (1 - Math.pow(1 - t, 3))).toLocaleString();
			if (t < 1) requestAnimationFrame(step);
			else el.textContent = text;
		};
		requestAnimationFrame(step);
	}

	static table(head, body) {
		if (!body.length) return PuUi.empty();
		const th = head.map(([label, num, hint]) => `<th class="${num ? "num" : ""}">${PuUi.esc(__(label))}${PuUi.hint(hint)}</th>`).join("");
		return `<table class="kpi-table"><thead><tr>${th}</tr></thead><tbody>${body.join("")}</tbody></table>`;
	}

	// "Team average 17" under a card, for one person's page. No average (null) shows nothing.
	static team_line(average, size) {
		if (average == null) return "";
		const tip = __("Average per team member ({0} people), same period and project. Colleagues' own numbers are never shown.", [size]);
		return `<div class="pu-team" title="${PuUi.esc(tip)}">${__("Team average")}: <b>${average}</b></div>`;
	}

	// A small "?" that explains a number. Hover shows it, a tap shows it as an alert (see the page).
	static hint(text) {
		return text ? ` <span class="pu-hint" tabindex="0" title="${PuUi.esc(__(text))}">?</span>` : "";
	}

	// Green for done, amber for waiting, red for stopped or problem. Anything unknown stays neutral.
	static pill(status) {
		const done = /^(Submitted|Paid|Completed|Approved|Acknowledged|Enabled|Ordered|Received|Delivered|Issued)$/;
		const waiting = /^(Draft|Pending|Partially|To |Initiated|Requested|On Hold)/;
		const stopped = /^(Cancelled|Rejected|Stopped|Closed|Disabled|Failed|Expired)$/;
		const colour = done.test(status) ? "green" : waiting.test(status) ? "amber" : stopped.test(status) ? "red" : "slate";
		return `<span class="kpi-pill kpi-pill-${colour}">${PuUi.esc(__(status || "-"))}</span>`;
	}

	// Yes is good, No needs a look.
	static yesno(value) {
		return value ? `<span class="kpi-pill kpi-pill-${value === "Yes" ? "green" : "red"}">${__(value)}</span>` : `<span class="text-muted">-</span>`;
	}

	static date(value) {
		return value ? moment(value).format("DD MMM YYYY") : "-";
	}

	// The project column holds one project, or several joined with commas.
	static text_or_dash(value) {
		return value ? PuUi.esc(value) : `<span class="text-muted">-</span>`;
	}
}

// A table that loads one page at a time from the server.
class PuPagedTable {
	// `searchable` adds a search box to the title row. The words typed go to `fetch` as the third argument.
	constructor({ parent, title, columns, fetch, searchable = false }) {
		this.columns = columns; // [{label, num, cell: (row) => html}]
		this.fetch = fetch; // (offset, limit, search) -> Promise<{total, rows}>
		this.size = 10;
		this.offset = 0;
		this.query = "";
		this.$root = $(`
			<div class="kpi-box">
				<div class="kpi-box-title"><span class="it-title">${__(title)}</span>${searchable ? this.search_box() : ""}<span class="it-actions"></span></div>
				<div class="kpi-scroll it-body"></div>
				<div class="kpi-pager"></div>
			</div>`).appendTo(parent);
		if (searchable) this.bind_search();
		this.$root.on("change", ".kpi-size", (e) => this.set_size(+e.target.value));
		this.$root.on("click", ".kpi-prev", () => this.load(this.offset - this.size));
		this.$root.on("click", ".kpi-next", () => this.load(this.offset + this.size));
	}

	search_box() {
		return `<span class="it-search-wrap">
			<svg class="it-search-icon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor"
				stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>
			<input type="text" class="it-search" placeholder="${__("Search records...")}" autocomplete="off" maxlength="120">
			<a class="it-search-clear" title="${__("Clear search")}">&times;</a>
		</span>`;
	}

	// Typing searches after a short pause. Escape or the cross clears the box.
	bind_search() {
		const run = frappe.utils.debounce((text) => this.set_search(text), 300);
		this.$root.on("input", ".it-search", (e) => run(e.target.value));
		// Do not return the comparison: jQuery treats a returned false as preventDefault, which blocks typing.
		this.$root.on("keydown", ".it-search", (e) => {
			if (e.key === "Escape") this.clear_search(true);
		});
		this.$root.on("click", ".it-search-clear, .it-search-reset", () => this.clear_search(true));
	}

	set_search(text) {
		const query = text.trim();
		if (query === this.query) return;
		this.query = query;
		this.$root.find(".it-search-wrap").toggleClass("has-text", !!query);
		this.load(0);
	}

	// Views call this with no argument when the list changes under it, and reload themselves afterwards.
	clear_search(reload = false) {
		const had_text = !!this.query || !!this.$root.find(".it-search").val();
		this.query = "";
		this.$root.find(".it-search").val("");
		this.$root.find(".it-search-wrap").removeClass("has-text");
		if (reload && had_text) this.load(0);
	}

	set_actions(html) {
		this.$root.find(".it-actions").html(html);
	}

	load(offset = 0) {
		this.offset = Math.max(0, offset);
		const token = (this.token = (this.token || 0) + 1);
		this.fetch(this.offset, this.size, this.query).then((data) => {
			if (token === this.token) this.render(data);
		});
	}

	render(data) {
		const head = this.columns.map((c) => [c.label, c.num]);
		const body = data.rows.map((r) => `<tr>${this.columns.map((c) => `<td class="${c.num ? "num" : ""}">${c.cell(r)}</td>`).join("")}</tr>`);
		const nothing = !body.length && this.query;
		this.$root.find(".it-body").html(nothing
			? PuUi.empty("No records match your search", "Check the spelling, or try fewer words.",
				`<a class="it-search-reset">${__("Clear search")}</a>`)
			: PuUi.table(head, body));
		this.render_pager(data.total);
	}

	render_pager(total) {
		const pages = Math.max(1, Math.ceil(total / this.size));
		const page = Math.floor(this.offset / this.size) + 1;
		const from = total ? this.offset + 1 : 0;
		const to = Math.min(this.offset + this.size, total);
		const sizes = [10, 25, 50, 100].map((n) => `<option ${n === this.size ? "selected" : ""}>${n}</option>`).join("");
		this.$root.find(".kpi-pager").html(`
			<span></span>
			<span class="kpi-pager-ctl">
				<span class="text-muted">${from}-${to} ${__("of")} ${total}</span>
				<select class="kpi-size form-control input-xs">${sizes}</select>
				<button class="btn btn-xs btn-default kpi-prev" ${page <= 1 ? "disabled" : ""}>&lsaquo; ${__("Prev")}</button>
				<b>${__("Page")} ${page} ${__("of")} ${pages}</b>
				<button class="btn btn-xs btn-default kpi-next" ${page >= pages ? "disabled" : ""}>${__("Next")} &rsaquo;</button>
			</span>`);
	}

	set_size(size) {
		this.size = size;
		this.load(0);
	}
}
