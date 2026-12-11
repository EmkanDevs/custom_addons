const IT_DETAIL_REPORT = "IT Activity Detail";

// Which Activity Detail view a clicked number opens.
const IT_DRILL = {
	tickets_assigned: "Tickets Raised",
	tickets_closed: "Tickets Closed",
	tickets_open: "Tickets Open",
	tasks_assigned: "Tasks Started",
	tasks_done: "Tasks Done",
	tasks_overdue: "Tasks Overdue",
	assets_added: "Assets Added",
	sims_added: "SIMs Added",
};

frappe.query_reports["IT Staff Performance Report"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date",
			default: frappe.datetime.month_start(), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date",
			default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project" },
		{ fieldname: "location", label: __("Location"), fieldtype: "Link", options: "Location" },
		{ fieldname: "it_user", label: __("IT User"), fieldtype: "Link", options: "User",
			get_query: () => ({ query: "custom_addons.it_kpi.scope.get_it_users_query" }) },
	],

	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		const activity = IT_DRILL[column.fieldname];
		if (!activity || !data || !data[column.fieldname]) return value;
		return `<a href="${it_detail_url(activity, data.user)}" target="_blank" rel="noopener">${value}</a>`;
	},
};

// Opens the Activity Detail report in a new tab with the same period plus the clicked number.
function it_detail_url(activity, user) {
	const current = frappe.query_report.get_filter_values() || {};
	const params = { from_date: current.from_date, to_date: current.to_date, activity, it_user: user };
	["project", "location"].forEach((key) => current[key] && (params[key] = current[key]));
	const query = Object.entries(params)
		.map(([k, v]) => `${k}=${encodeURIComponent(v)}`)
		.join("&");
	return `/app/query-report/${encodeURIComponent(IT_DETAIL_REPORT)}?${query}`;
}
