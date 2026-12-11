try {
	delete localStorage["_page:it-staff-performance"];
} catch (e) {}

// Parts are inlined by Frappe's include directive (no build step).
{% include "custom_addons/it_kpi/page/it_staff_performance/filters.js" %}
{% include "custom_addons/it_kpi/page/it_staff_performance/widgets.js" %}
{% include "custom_addons/it_kpi/page/it_staff_performance/dashboard_view.js" %}
{% include "custom_addons/it_kpi/page/it_staff_performance/performance_view.js" %}
{% include "custom_addons/it_kpi/page/it_staff_performance/inventory_view.js" %}
{% include "custom_addons/it_kpi/page/it_staff_performance/side_panel.js" %}
{% include "custom_addons/it_kpi/page/it_staff_performance/pending_view.js" %}
{% include "custom_addons/it_kpi/page/it_staff_performance/tickets_view.js" %}
{% include "custom_addons/it_kpi/page/it_staff_performance/tasks_view.js" %}
{% include "custom_addons/it_kpi/page/it_staff_performance/todo_view.js" %}
{% include "custom_addons/it_kpi/page/it_staff_performance/score_history.js" %}
{% include "custom_addons/it_kpi/page/it_staff_performance/evaluations_view.js" %}
{% include "custom_addons/it_kpi/page/it_staff_performance/evaluation_dialog.js" %}

// Reuse the warehouse dashboard styles (kpi-* classes) instead of copying 700 lines of CSS.
frappe.dom.set_style(`{% include "custom_addons/warehouse_kpi/page/warehouse_staff_performance/warehouse_staff_performance.css" %}`, "it-kpi-style");

// Page styles are in styles.css. The warehouse stylesheet above is the base, this file adds to it.
frappe.dom.set_style(`{% include "custom_addons/it_kpi/page/it_staff_performance/styles.css" %}`, "it-kpi-extra");

const IT_API = "custom_addons.it_kpi.api.";
// Four tabs, like the warehouse page. Tickets, assets, SIMs and tasks live inside the Dashboard.
const IT_TABS = [
	["dashboard", "Dashboard"],
	["performance", "Performance Report"],
	["attention", "Needs Attention"],
	["evaluations", "Evaluations"],
];
// Record views inside the Dashboard. A click elsewhere on one of these opens the Dashboard.
const IT_DASHBOARD_DETAILS = ["tickets", "assets", "sims", "tasks"];

frappe.pages["it-staff-performance"].on_page_load = function (wrapper) {
	frappe.xcall(IT_API + "get_page_context").then((context) => new ItPage(wrapper, context));
};

class ItPage {
	constructor(wrapper, context) {
		this.context = context;
		this.tab = "dashboard";
		this.loaded = {};
		this.pending = null; // a click on the Dashboard waiting for its tab to load
		this.view_as = this.initial_view();
		this.page = frappe.ui.make_app_page({
			parent: wrapper,
			title: __("IT Staff Performance Dashboard"),
			single_column: true,
		});
		this.build_layout();
		this.filters = new ItFilters({
			parent: this.$body.find(".kpi-filters-slot"),
			on_change: () => this.refresh(),
		});
		this.panel = new ItSidePanel();
		this.build_views();
		this.build_view_menu();
		this.page.set_primary_action(__("Export All to Excel"), () => this.export_excel(), "es-line-download");
		this.apply_view().then(() => this.refresh());
	}

	// The banner is for a person looking at their own records. It ignores the filters, so it does not flicker with them.
	load_nudge() {
		if (!this.filters.locked) return this.nudge.show(null);
		frappe.xcall(IT_API + "get_nudges", { view_as: this.view_as }).then((nudges) => this.nudge.show(nudges));
	}

	// While the page waits for data, old content dims and empty boxes shimmer. A short delay avoids a flash on fast loads.
	busy(change) {
		this.inflight = Math.max(0, (this.inflight || 0) + change);
		clearTimeout(this.busy_timer);
		if (this.inflight) {
			this.busy_timer = setTimeout(() => this.$body.addClass("it-busy"), 150);
		} else {
			this.$body.removeClass("it-busy");
		}
	}

	values() {
		return { ...this.filters.get_values(), view_as: this.view_as };
	}

	// Only managers can switch. The server narrows to the user's own records for "IT User".
	initial_view() {
		if (this.context.is_staff_only) return "IT User";
		try {
			return localStorage.getItem("it_kpi_view_as") === "IT User" ? "IT User" : "IT Manager";
		} catch (e) {
			return "IT Manager";
		}
	}

	build_view_menu() {
		if (this.context.is_staff_only) return;
		const group = __("View as {0}", [__(this.view_as)]);
		this.page.clear_inner_toolbar();
		["IT Manager", "IT User"].forEach((mode) => {
			this.page.add_inner_button(__("View as {0}", [__(mode)]), () => this.set_view(mode), group);
		});
	}

	set_view(mode) {
		if (mode === this.view_as) return;
		this.view_as = mode;
		try {
			localStorage.setItem("it_kpi_view_as", mode);
		} catch (e) {}
		this.build_view_menu();
		this.apply_view().then(() => this.refresh());
	}

	apply_view() {
		const own = this.view_as === "IT User";
		this.views.evaluations.set_can_evaluate(this.context.can_evaluate && !own);
		return this.filters.set_user_locked(own || this.context.is_staff_only).then(() => this.load_nudge());
	}

	// Open the records behind a number: pick the user, switch tab, then load it with the choice.
	open_drill({ tab, user, ...opts }) {
		const inside_dashboard = IT_DASHBOARD_DETAILS.includes(tab);
		this.pending = inside_dashboard ? { tab: "dashboard", opts: { detail: tab, ...opts } } : { tab, opts };
		this.show_tab(this.pending.tab, false);
		if (user && user !== this.filters.value("it_user")) this.filters.pick_user(user);
		else this.refresh();
	}

	// POST download: the server answers with the file, so the filters never go in the URL.
	export_excel() {
		if (!this.filters.is_valid()) return frappe.msgprint(__("Select a valid date range first."));
		open_url_post(`/api/method/${IT_API}export_excel`, { filters: JSON.stringify(this.values()) });
	}

	build_views() {
		const call = (method, args) => {
			this.busy(1);
			return frappe.xcall(IT_API + method, { filters: this.values(), ...args }).finally(() => this.busy(-1));
		};
		const pane = (key) => this.$body.find(`.kpi-tab-${key}`).empty();
		this.views = {
			dashboard: new ItDashboard({
				parent: pane("dashboard"), fetch: () => call("get_dashboard"), call,
				on_pick_company: (name) => this.filters.pick_company(name),
				personal: () => !!this.filters.value("it_user"),
				fetch_team: () => call("get_team_average"),
				on_drill: (drill) => this.open_drill(drill),
			}),
			performance: new ItPerformance({
				parent: pane("performance"),
				fetch: () => call("get_staff"),
				fetch_team: () => (this.filters.value("it_user") ? call("get_team_average") : Promise.resolve(null)),
				on_pick_user: (user) => this.filters.pick_user(user),
				on_drill: (drill) => this.open_drill(drill),
			}),
			attention: new ItAttentionView({ parent: pane("attention"), call }),
			evaluations: new ItEvaluations({
				parent: pane("evaluations"),
				call,
				can_evaluate: this.context.can_evaluate,
				on_new: () => this.open_evaluation_dialog(null),
				on_edit: (doc) => this.open_evaluation_dialog(doc),
			}),
		};
	}

	open_evaluation_dialog(doc) {
		frappe.xcall(IT_API + "get_evaluation_form").then((form) => {
			new ItEvaluationDialog({ form, doc, on_saved: (name) => this.views.evaluations.load(name) });
		});
	}

	build_layout() {
		const tabs = IT_TABS.map(([key, label], i) =>
			`<a class="kpi-tab ${i ? "" : "active"}" data-tab="${key}">${__(label)}</a>`
		).join("");
		const panes = IT_TABS.map(([key], i) => `<div class="kpi-tab-${key}" ${i ? 'style="display:none"' : ""}></div>`).join("");
		this.$body = $(`
			<div class="kpi-page">
				<div class="it-nudge-slot"></div>
				<div class="it-sentinel"></div>
				<div class="it-sticky">
					<div class="kpi-tabs">${tabs}</div>
					<div class="kpi-filters-slot"></div>
				</div>
				${panes}
			</div>
		`).appendTo(this.page.main);
		this.nudge = new ItNudge({
			parent: this.$body.find(".it-nudge-slot"),
			on_show: () => this.open_drill({ tab: "attention", kind: "pending" }),
		});
		this.setup_sticky();
		this.setup_count_up();
		// A tooltip needs a mouse, so a tap on a "?" shows its text as an alert.
		this.$body.on("click", ".it-hint", (e) => frappe.show_alert({ message: $(e.currentTarget).attr("title"), indicator: "blue" }, 8));
		this.$body.on("click", ".it-empty-reset", () => this.filters.reset());
		this.$body.on("click", ".it-doc", (e) => {
			const $a = $(e.currentTarget);
			this.panel.open_document($a.data("doctype"), $a.data("name"));
		});
		this.$body.on("click", ".kpi-tab", (e) => {
			this.pending = null;
			this.show_tab($(e.currentTarget).data("tab"));
		});
	}

	// The tabs and filters stay under whatever is above them while you scroll. Frappe slides the page title away on
	// the way down and brings it back on the way up, so the offset is measured again while you scroll.
	// Once stuck, the bar shrinks (see styles.css).
	setup_sticky() {
		const $sticky = this.$body.find(".it-sticky");
		const sentinel = this.$body.find(".it-sentinel")[0];
		const place = () => {
			if (!$sticky.is(":visible")) return; // another page is showing
			const navbar = document.querySelector(".navbar");
			const head = document.querySelector(".page-head");
			const floor = navbar ? navbar.getBoundingClientRect().bottom : 48;
			const top = Math.round(Math.max(floor, head ? head.getBoundingClientRect().bottom : 0));
			$sticky.css("top", `${top}px`).toggleClass("it-stuck", sentinel.getBoundingClientRect().top < top);
		};
		// Frappe's title slides with a short animation after the scroll stops, so keep measuring for a moment.
		let keep_going_until = 0;
		let running = false;
		const loop = () => {
			place();
			if (performance.now() < keep_going_until) requestAnimationFrame(loop);
			else running = false;
		};
		const schedule = () => {
			keep_going_until = performance.now() + 1500;
			if (!running) {
				running = true;
				requestAnimationFrame(loop);
			}
		};
		place();
		// Capture phase, so scrolling inside the page container is caught as well as window scrolling.
		if (window.__it_sticky_handler) {
			window.removeEventListener("scroll", window.__it_sticky_handler, true);
			window.removeEventListener("resize", window.__it_sticky_handler);
		}
		window.__it_sticky_handler = schedule;
		window.addEventListener("scroll", schedule, true);
		window.addEventListener("resize", schedule);
	}

	// Any card added to the page counts up from zero.
	setup_count_up() {
		const cards = (node) => (node.nodeType !== 1 ? [] : node.matches(".kpi-stat") ? [node] : [...node.querySelectorAll(".kpi-stat")]);
		new MutationObserver((mutations) =>
			mutations.forEach((m) => m.addedNodes.forEach((node) => cards(node).forEach((card) => ItUi.count_up(card))))
		).observe(this.$body[0], { childList: true, subtree: true });
	}

	show_tab(key, load = true) {
		this.$body.find(".kpi-tab").removeClass("active").filter(`[data-tab=${key}]`).addClass("active");
		IT_TABS.forEach(([k]) => this.$body.find(`.kpi-tab-${k}`).toggle(k === key));
		this.tab = key;
		if (load) this.load_tab();
	}

	// A tab loads when first opened, and again after any filter change.
	load_tab() {
		if (this.loaded[this.tab]) return;
		this.loaded[this.tab] = true;
		const wanted = this.pending && this.pending.tab === this.tab;
		const drill = wanted ? this.pending.opts : {};
		if (wanted) this.pending = null;
		const view = this.views[this.tab];
		view.reset ? view.reset(drill) : view.load();
	}

	refresh() {
		if (!this.filters.is_valid()) return;
		this.loaded = {};
		this.load_tab();
	}
}
