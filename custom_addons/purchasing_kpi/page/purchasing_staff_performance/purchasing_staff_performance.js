try {
	delete localStorage["_page:purchasing-staff-performance"];
} catch (e) {}

// Parts are inlined by Frappe's include directive (no build step).
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/batch.js" %}
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/filters.js" %}
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/widgets.js" %}
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/side_panel.js" %}
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/records_view.js" %}
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/todo_view.js" %}
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/dashboard_view.js" %}
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/performance_view.js" %}
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/attention_view.js" %}
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/pipeline_view.js" %}
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/spend_view.js" %}
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/score_history.js" %}
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/evaluations_view.js" %}
{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/evaluation_dialog.js" %}

// This page looks like the IT page, so it reuses its styles instead of copying them. The IT rules are tied to
// the IT route, so the route name is swapped for this page's. The warehouse styles are the base of both.
frappe.dom.set_style(`{% include "custom_addons/warehouse_kpi/page/warehouse_staff_performance/warehouse_staff_performance.css" %}`, "pu-kpi-style");
frappe.dom.set_style(
	`{% include "custom_addons/it_kpi/page/it_staff_performance/styles.css" %}`
		.replaceAll('data-route="it-staff-performance"', 'data-route="purchasing-staff-performance"'),
	"pu-kpi-it-style"
);
frappe.dom.set_style(`{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/styles.css" %}`, "pu-kpi-extra");
frappe.dom.set_style(`{% include "custom_addons/purchasing_kpi/page/purchasing_staff_performance/polish.css" %}`, "pu-kpi-polish");

const PU_API = "custom_addons.purchasing_kpi.api.";
const PU_TABS = [
	["dashboard", "Dashboard"],
	["performance", "Performance Report"],
	["pipeline", "Pipeline"],
	["spend", "Spend"],
	["attention", "Needs Attention"],
	["evaluations", "Evaluations"],
];

const PU_BATCH = new PuBatch();

// The Dashboard's first data is asked for together with the page context, not after it. It is the data of the
// default view (this month, the whole team). If the page ends up asking for something else, it is not used.
function pu_prefetch_dashboard() {
	const today = frappe.datetime.get_today();
	let view_as = "Procurement Manager";
	try {
		if (localStorage.getItem("pu_kpi_view_as") === "Purchase User") view_as = "Purchase User";
	} catch (e) {}
	if (view_as !== "Procurement Manager") return;
	const filters = { from_date: today.slice(0, 8) + "01", to_date: today, buyer: null, project: null, view_as };
	PU_BATCH.prefetch([["get_dashboard", { filters }], ["get_documents", { filters, kind: "supplier" }]]);
}

frappe.pages["purchasing-staff-performance"].on_page_load = function (wrapper) {
	pu_prefetch_dashboard();
	frappe.xcall(PU_API + "get_page_context").then((context) => new PuPage(wrapper, context));
};

class PuPage {
	constructor(wrapper, context) {
		this.context = context;
		PuUi.currency = context.currency;
		this.tab = "dashboard";
		this.loaded = {};
		this.pending = null; // a click on the Performance tab waiting for the Dashboard to load
		this.view_as = this.initial_view();
		this.page = frappe.ui.make_app_page({
			parent: wrapper,
			title: __("Purchasing Staff Performance Dashboard"),
			single_column: true,
		});
		this.build_layout();
		this.filters = new PuFilters({ parent: this.$body.find(".kpi-filters-slot"), on_change: () => this.refresh() });
		this.panel = new PuSidePanel();
		this.build_views();
		this.build_view_menu();
		this.page.set_primary_action(__("Export All to Excel"), () => this.export_excel(), "es-line-download");
		this.apply_view().then(() => this.refresh());
	}

	// The banner is for a person looking at their own records. It ignores the filters, so it does not flicker with them.
	load_nudge() {
		if (!this.filters.locked) return this.nudge.show(null);
		frappe.xcall(PU_API + "get_nudges", { view_as: this.view_as }).then((nudges) => this.nudge.show(nudges));
	}

	// While the page waits for data, old content dims and empty boxes shimmer. A short delay avoids a flash on fast loads.
	busy(change) {
		this.inflight = Math.max(0, (this.inflight || 0) + change);
		clearTimeout(this.busy_timer);
		if (this.inflight) this.busy_timer = setTimeout(() => this.$body.addClass("it-busy"), 150);
		else this.$body.removeClass("it-busy");
	}

	values() {
		return { ...this.filters.get_values(), view_as: this.view_as };
	}

	// Only managers can switch. The server narrows to the user's own records for "Purchase User".
	initial_view() {
		if (this.context.is_staff_only) return "Purchase User";
		try {
			return localStorage.getItem("pu_kpi_view_as") === "Purchase User" ? "Purchase User" : "Procurement Manager";
		} catch (e) {
			return "Procurement Manager";
		}
	}

	build_view_menu() {
		if (this.context.is_staff_only) return;
		const group = __("View as {0}", [__(this.view_as)]);
		this.page.clear_inner_toolbar();
		["Procurement Manager", "Purchase User"].forEach((mode) => {
			this.page.add_inner_button(__("View as {0}", [__(mode)]), () => this.set_view(mode), group);
		});
	}

	set_view(mode) {
		if (mode === this.view_as) return;
		this.view_as = mode;
		try {
			localStorage.setItem("pu_kpi_view_as", mode);
		} catch (e) {}
		this.build_view_menu();
		this.apply_view().then(() => this.refresh());
	}

	apply_view() {
		this.views.evaluations.set_can_evaluate(this.context.can_evaluate && this.view_as !== "Purchase User");
		const locked = this.filters.set_user_locked(this.view_as === "Purchase User" || this.context.is_staff_only);
		return locked.then(() => this.load_nudge());
	}

	// Open the records behind a number: pick the user, switch to the Dashboard, then load it with the choice.
	open_drill({ tab = "dashboard", kind, user, ...opts }) {
		this.pending = tab === "dashboard" ? { tab, opts: { detail: kind, ...opts } } : { tab, opts: { kind, ...opts } };
		this.show_tab(tab, false);
		if (user && user !== this.filters.value("buyer")) this.filters.pick_user(user);
		else this.refresh();
	}

	// The server builds the workbook in a background job, because a big one can outlast a web request.
	// The job tells this browser when the file is ready. The bell notification keeps a link to it.
	export_excel() {
		if (!this.filters.is_valid()) return frappe.msgprint(__("Select a valid date range first."));
		this.listen_for_export();
		frappe
			.call({ method: `${PU_API}export_excel`, args: { filters: JSON.stringify(this.values()) } })
			.then((r) => {
				const queued = r.message && r.message.queued;
				frappe.show_alert({
					message: queued
						? __("Preparing your Excel file. It will download when ready.")
						: __("Your Excel file is still being prepared."),
					indicator: "blue",
				});
			});
	}

	listen_for_export() {
		if (this.export_listening) return;
		this.export_listening = true;
		frappe.realtime.on("kpi_export_ready", (data) => {
			if (data.page !== "purchasing") return;
			const link = document.createElement("a");
			link.href = data.file_url;
			link.download = data.file_name;
			document.body.appendChild(link);
			link.click();
			link.remove();
			frappe.show_alert({ message: __("Your Excel file is ready."), indicator: "green" });
		});
		frappe.realtime.on("kpi_export_failed", (data) => {
			if (data.page !== "purchasing") return;
			frappe.msgprint(__("The Excel file could not be built. Please try again, or narrow the filters."));
		});
	}

	build_views() {
		const call = (method, args) => {
			this.busy(1);
			return PU_BATCH.call(method, { filters: this.values(), ...args }).finally(() => this.busy(-1));
		};
		const pane = (key) => this.$body.find(`.kpi-tab-${key}`).empty();
		this.views = {
			dashboard: new PuDashboard({
				parent: pane("dashboard"),
				call,
				sources: this.context.sources,
				personal: () => !!this.filters.value("buyer"),
				on_drill: (drill) => this.open_drill(drill),
			}),
			performance: new PuPerformance({
				parent: pane("performance"),
				fetch: () => call("get_staff"),
				fetch_team: () => (this.filters.value("buyer") ? call("get_team_average") : Promise.resolve(null)),
				sources: this.context.sources,
				on_pick_user: (user) => this.filters.pick_user(user),
				on_drill: (drill) => this.open_drill(drill),
			}),
			pipeline: new PuPipelineView({ parent: pane("pipeline"), call }),
			spend: new PuSpendView({ parent: pane("spend"), call, on_drill: (drill) => this.open_drill(drill) }),
			attention: new PuAttentionView({ parent: pane("attention"), call }),
			evaluations: new PuEvaluations({
				parent: pane("evaluations"),
				call,
				can_evaluate: this.context.can_evaluate,
				on_new: () => this.open_evaluation_dialog(null),
				on_edit: (doc) => this.open_evaluation_dialog(doc),
			}),
		};
	}

	open_evaluation_dialog(doc) {
		frappe.xcall(PU_API + "get_evaluation_form").then((form) => {
			new PuEvaluationDialog({ form, doc, on_saved: (name) => this.views.evaluations.load(name) });
		});
	}

	build_layout() {
		const tabs = PU_TABS.map(([key, label], i) => `<a class="kpi-tab ${i ? "" : "active"}" data-tab="${key}">${__(label)}</a>`).join("");
		const panes = PU_TABS.map(([key], i) => `<div class="kpi-tab-${key}" ${i ? 'style="display:none"' : ""}></div>`).join("");
		this.$body = $(`
			<div class="kpi-page">
				<div class="pu-nudge-slot"></div>
				<div class="it-sentinel"></div>
				<div class="it-sticky">
					<div class="kpi-tabs">${tabs}</div>
					<div class="kpi-filters-slot"></div>
				</div>
				${panes}
			</div>
		`).appendTo(this.page.main);
		this.nudge = new PuNudge({
			parent: this.$body.find(".pu-nudge-slot"),
			on_show: () => this.open_drill({ tab: "attention", kind: "pending" }),
		});
		this.setup_sticky();
		this.setup_count_up();
		this.$body.on("click", ".it-empty-reset", () => this.filters.reset());
		// A tooltip needs a mouse, so a tap on a "?" shows its text as an alert.
		this.$body.on("click", ".pu-hint", (e) => frappe.show_alert({ message: $(e.currentTarget).attr("title"), indicator: "blue" }, 8));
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
	setup_sticky() {
		const $sticky = this.$body.find(".it-sticky");
		const sentinel = this.$body.find(".it-sentinel")[0];
		const place = () => {
			if (!$sticky.is(":visible")) return; // another page is showing
			const navbar = document.querySelector(".navbar");
			const head = document.querySelector(".page-head");
			const floor = navbar ? navbar.getBoundingClientRect().bottom : 48;
			const top = Math.round(Math.max(floor, head ? head.getBoundingClientRect().bottom : 0));
			// Decide "stuck" from the scroll position alone, using the title's full height. The title slides in and
			// out while you scroll, so its live position would flip the bar between stuck and not stuck.
			const rest = Math.round(floor + (head ? head.offsetHeight : 0));
			const stuck = sentinel.getBoundingClientRect().top < rest;
			$sticky.css("top", `${top}px`).toggleClass("it-stuck", stuck);
			// The stuck bar is shorter. Keep the page the same height, or a short page shrinks, the browser
			// moves the scroll position, the bar un-sticks and grows again, and it flickers.
			if (!stuck) full_height = $sticky.outerHeight();
			$sticky.css("margin-bottom", stuck ? `${Math.max(0, full_height - $sticky.outerHeight())}px` : "");
		};
		let full_height = 0;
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
		if (window.__ac_sticky_handler) {
			window.removeEventListener("scroll", window.__ac_sticky_handler, true);
			window.removeEventListener("resize", window.__ac_sticky_handler);
		}
		window.__ac_sticky_handler = schedule;
		window.addEventListener("scroll", schedule, true);
		window.addEventListener("resize", schedule);
	}

	// Any card added to the page counts up from zero.
	setup_count_up() {
		const cards = (node) => (node.nodeType !== 1 ? [] : node.matches(".kpi-stat") ? [node] : [...node.querySelectorAll(".kpi-stat")]);
		new MutationObserver((mutations) =>
			mutations.forEach((m) => m.addedNodes.forEach((node) => cards(node).forEach((card) => PuUi.count_up(card))))
		).observe(this.$body[0], { childList: true, subtree: true });
	}

	show_tab(key, load = true) {
		const $active = this.$body.find(".kpi-tab").removeClass("active").filter(`[data-tab=${key}]`).addClass("active");
		// On a phone the tab row scrolls sideways, so bring the open tab into view
		$active[0]?.scrollIntoView({ inline: "nearest", block: "nearest" });
		PU_TABS.forEach(([k]) => this.$body.find(`.kpi-tab-${k}`).toggle(k === key));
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
