// Filter bar. No Apply button: any change refreshes after a debounce.

const IT_DEBOUNCE_MS = 400;
const IT_COMPANY_SCOPES = ["All", "CPC", "Non-CPC"];
const IT_DEFAULT_SCOPE = "All";

class ItFilters {
	// The lists read this to decide whether to show a Company column.
	static company_scope = IT_DEFAULT_SCOPE;

	constructor({ parent, on_change }) {
		this.on_change = frappe.utils.debounce(on_change, IT_DEBOUNCE_MS);
		this.controls = {};
		this.$root = $(`
			<div class="kpi-filters">
				<div class="kpi-filter kpi-f-period"></div>
				<div class="kpi-filter kpi-f-from"></div>
				<div class="kpi-filter kpi-f-to"></div>
				<div class="kpi-filter kpi-f-company_scope"></div>
				<div class="kpi-filter kpi-f-company" style="display:none"></div>
				<div class="kpi-filter kpi-f-it_user"></div>
				<div class="kpi-filter kpi-f-project"></div>
				<div class="kpi-filter kpi-f-location"></div>
				<div class="kpi-filter kpi-f-reset"><button class="btn btn-default btn-sm">${__("Reset")}</button></div>
			</div>
			<div class="kpi-filter-note"></div>
			<div class="it-chips"></div>
		`).appendTo(parent);
		parent.on("click", ".it-chip-x", (e) => this.clear_one($(e.currentTarget).data("key")));
		this.make_controls();
		this.$root.find(".kpi-f-reset button").on("click", () => this.reset());
		this.apply_defaults();
	}

	make_controls() {
		const add = (key, df) => {
			this.controls[key] = frappe.ui.form.make_control({
				parent: this.$root.find(`.kpi-f-${df.slot || key}`),
				// The placeholder names an empty box once the labels are hidden (the bar shrinks when it sticks).
				df: { ...df, fieldname: key, placeholder: df.fieldtype === "Link" ? df.label : undefined, change: () => this.changed() },
				render_input: true,
			});
		};
		add("period", {
			fieldtype: "Select", label: __("Period"), slot: "period",
			options: ["Today", "This Week", "This Month", "This Quarter", "This Half Year", "This Year", "Custom Range"],
		});
		add("from_date", { fieldtype: "Date", label: __("From Date"), slot: "from" });
		add("to_date", { fieldtype: "Date", label: __("To Date"), slot: "to" });
		add("company_scope", { fieldtype: "Select", label: __("Company"), options: IT_COMPANY_SCOPES.join("\n") });
		add("company", { fieldtype: "Select", label: __("Non-CPC Company"), options: "" });
		add("project", { fieldtype: "Link", options: "Project", label: __("Project") });
		add("location", { fieldtype: "Link", options: "Location", label: __("Location") });
		add("it_user", {
			fieldtype: "Link", options: "User", label: __("IT User"),
			get_query: () => ({ query: "custom_addons.it_kpi.scope.get_it_users_query" }),
		});
	}

	// A staff user sees their own name, read only. The server applies the same rule.
	// Leaving the locked state clears the value so it cannot linger.
	set_user_locked(locked) {
		this.locked = locked;
		const done = this.set_silently({ it_user: locked ? frappe.session.user : "" });
		const control = this.controls.it_user;
		control.df.read_only = locked ? 1 : 0;
		control.refresh();
		return done; // resolves once the value is really set, so callers can refresh safely
	}

	// Clicking a person in a table narrows every tab to them.
	pick_user(user) {
		if (!this.locked) this.controls.it_user.set_value(user);
	}

	// Back to this month, no dates, no user. A locked user stays their own name.
	apply_defaults() {
		const user = this.locked ? frappe.session.user : "";
		return this.set_silently({
			period: "This Month", from_date: "", to_date: "", it_user: user, project: "", location: "",
			company_scope: IT_DEFAULT_SCOPE, company: "",
		})
			.then(() => this.sync_ui());
	}

	reset() {
		this.apply_defaults().then(() => this.on_change());
	}

	changed() {
		if (this.silent) return;
		this.sync_ui();
		if (this.is_valid()) this.on_change();
	}

	sync_ui() {
		const custom = this.value("period") === "Custom Range";
		this.$root.find(".kpi-f-from, .kpi-f-to").toggle(custom);
		const scope = this.value("company_scope") || IT_DEFAULT_SCOPE;
		ItFilters.company_scope = scope;
		this.$root.find(".kpi-f-company").toggle(scope === "Non-CPC");
		if (scope === "Non-CPC") this.load_companies();
		this.mark_active();
		this.show_note();
	}

	// A filter that is set gets a blue outline, so it is clear what narrows the page.
	mark_active() {
		const active = {
			period: this.value("period") !== "This Month",
			from: this.value("period") === "Custom Range",
			to: this.value("period") === "Custom Range",
			it_user: !!this.value("it_user") && !this.locked,
			project: !!this.value("project"),
			location: !!this.value("location"),
			company_scope: this.value("company_scope") !== IT_DEFAULT_SCOPE,
			company: !!this.value("company"),
		};
		Object.entries(active).forEach(([key, on]) => this.$root.find(`.kpi-f-${key}`).toggleClass("kpi-filter-active", on));
		this.$root.closest(".kpi-page").toggleClass("it-filtered", Object.values(active).some(Boolean));
		this.render_chips();
	}

	// One chip per filter that is set. The cross removes just that filter.
	render_chips() {
		const { from_date, to_date } = this.range();
		const period = this.value("period");
		const chips = [];
		if (period === "Custom Range") chips.push(["period", `${__("Period")}: ${this.fmt(from_date)} - ${this.fmt(to_date)}`]);
		else if (period !== "This Month") chips.push(["period", `${__("Period")}: ${__(period)}`]);
		if (this.value("it_user") && !this.locked) chips.push(["it_user", `${__("IT User")}: ${this.value("it_user")}`]);
		if (this.value("project")) chips.push(["project", `${__("Project")}: ${this.value("project")}`]);
		if (this.value("location")) chips.push(["location", `${__("Location")}: ${this.value("location")}`]);
		if (this.value("company_scope") !== IT_DEFAULT_SCOPE) chips.push(["company_scope", `${__("Company")}: ${__(this.value("company_scope"))}`]);
		if (this.value("company")) chips.push(["company", `${__("Non-CPC Company")}: ${this.value("company")}`]);
		const html = chips.map(([key, label]) =>
			`<span class="it-chip">${frappe.utils.escape_html(label)}<a class="it-chip-x" data-key="${key}" title="${__("Remove")}">&times;</a></span>`
		).join("");
		this.$root.siblings(".it-chips").html(html);
	}

	clear_one(key) {
		const cleared = {
			period: { period: "This Month", from_date: "", to_date: "" },
			company_scope: { company_scope: IT_DEFAULT_SCOPE, company: "" },
		}[key] || { [key]: "" };
		this.set_silently(cleared).then(() => {
			this.sync_ui();
			this.on_change();
		});
	}

	// Open one company from the By Company table.
	pick_company(name) {
		this.set_silently({ company_scope: "Non-CPC", company: name }).then(() => {
			this.sync_ui();
			this.on_change();
		});
	}

	// The list holds every non-CPC company on this site, so it does not depend on the period.
	load_companies() {
		if (this.companies_loaded) return this.fill_companies(this.companies_loaded);
		frappe.xcall(IT_API + "get_company_names", { filters: {} }).then((names) => {
			this.companies_loaded = names;
			this.fill_companies(names);
		});
	}

	fill_companies(names) {
		const control = this.controls.company;
		const current = control.get_value() || "";
		control.df.options = ["", ...names];
		control.set_options(current);
		if (current) control.set_input(current);
	}

	is_valid() {
		const { from_date, to_date } = this.range();
		return !!from_date && !!to_date && from_date <= to_date;
	}

	show_note() {
		const { from_date, to_date } = this.range();
		let text = "";
		if (from_date > to_date) {
			text = __("From date must be on or before To date");
		} else if (this.value("period") !== "Custom Range") {
			text = `${this.fmt(from_date)} ${__("to")} ${this.fmt(to_date)}`;
		}
		// Tickets and tasks have no location, so say what a location does.
		if (this.value("location")) text += `${text ? "  |  " : ""}${__("Location filters assets and SIMs only.")}`;
		this.$root.siblings(".kpi-filter-note").text(text).toggleClass("text-danger", from_date > to_date);
	}

	range() {
		const today = frappe.datetime.get_today();
		const period = this.value("period");
		if (period === "Today") return { from_date: today, to_date: today };
		if (period === "This Week") {
			const monday = frappe.datetime.add_days(today, -((moment(today).day() + 6) % 7));
			return { from_date: monday, to_date: today };
		}
		if (period === "This Month") return { from_date: today.slice(0, 8) + "01", to_date: today };
		const start = this.period_start(period, today);
		if (start) return { from_date: start, to_date: today };
		// A cleared date falls back to this month, the same default the server uses.
		return {
			from_date: this.value("from_date") || today.slice(0, 8) + "01",
			to_date: this.value("to_date") || today,
		};
	}

	// Quarter, half year and year all run from their first day up to today.
	period_start(period, today) {
		const day = moment(today);
		if (period === "This Quarter") return day.startOf("quarter").format("YYYY-MM-DD");
		if (period === "This Half Year") return day.month(day.month() < 6 ? 0 : 6).startOf("month").format("YYYY-MM-DD");
		if (period === "This Year") return day.startOf("year").format("YYYY-MM-DD");
		return null;
	}

	get_values() {
		return {
			...this.range(),
			it_user: this.value("it_user") || null,
			project: this.value("project") || null,
			location: this.value("location") || null,
			company_scope: this.value("company_scope") || IT_DEFAULT_SCOPE,
			company: this.value("company") || null,
		};
	}

	value(key) {
		return this.controls[key].get_value();
	}

	set_silently(values) {
		this.silent = true;
		const sets = Object.entries(values).map(([key, value]) => this.controls[key].set_value(value));
		return Promise.all(sets).finally(() => (this.silent = false));
	}

	fmt(date) {
		return moment(date).format("DD MMM YYYY");
	}
}
