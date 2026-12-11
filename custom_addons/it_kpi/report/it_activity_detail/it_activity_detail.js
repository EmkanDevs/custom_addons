frappe.query_reports["IT Activity Detail"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date",
			default: frappe.datetime.month_start(), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date",
			default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "activity", label: __("Activity"), fieldtype: "Select", reqd: 1,
			options: ["Tickets Raised", "Tickets Closed", "Tickets Open", "Tasks Started", "Tasks Done",
				"Tasks Overdue", "Assets Added", "SIMs Added"],
			default: "Tickets Raised" },
		{ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project" },
		{ fieldname: "location", label: __("Location"), fieldtype: "Link", options: "Location" },
		{ fieldname: "it_user", label: __("IT User"), fieldtype: "Link", options: "User",
			get_query: () => ({ query: "custom_addons.it_kpi.scope.get_it_users_query" }) },
	],
};
