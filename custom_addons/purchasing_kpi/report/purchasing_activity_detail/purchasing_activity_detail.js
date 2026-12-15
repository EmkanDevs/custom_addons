frappe.query_reports["Purchasing Activity Detail"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date",
			default: frappe.datetime.month_start(), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date",
			default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "activity", label: __("Document Type"), fieldtype: "Select", reqd: 1,
			options: ["Suppliers"],
			default: "Suppliers" },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: ["", "submitted", "draft"] },
		{ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project" },
		{ fieldname: "buyer", label: __("Buyer"), fieldtype: "Link", options: "User",
			get_query: () => ({ query: "custom_addons.purchasing_kpi.scope.get_team_users_query" }) },
	],
};
