const AC_DETAIL_REPORT = "Accounts Activity Detail";

frappe.query_reports["Accounts Staff Performance Report"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date",
			default: frappe.datetime.month_start(), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date",
			default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project" },
		{ fieldname: "accountant", label: __("Accountant"), fieldtype: "Link", options: "User",
			get_query: () => ({ query: "custom_addons.accounts_kpi.scope.get_team_users_query" }) },
	],

	// A document count opens the Activity Detail report for that document type and person.
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (!column.fieldname.endsWith("_docs") || !data || !data[column.fieldname]) return value;
		return `<a href="${ac_detail_url(column.label, data.user)}" target="_blank" rel="noopener">${value}</a>`;
	},
};

// Opens the Activity Detail report in a new tab with the same period plus the clicked number.
function ac_detail_url(activity, user) {
	const current = frappe.query_report.get_filter_values() || {};
	const params = { from_date: current.from_date, to_date: current.to_date, activity, accountant: user };
	if (current.project) params.project = current.project;
	const query = Object.entries(params).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
	return `/app/query-report/${encodeURIComponent(AC_DETAIL_REPORT)}?${query}`;
}
