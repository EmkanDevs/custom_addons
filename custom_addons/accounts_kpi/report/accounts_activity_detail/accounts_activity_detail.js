frappe.query_reports["Accounts Activity Detail"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date",
			default: frappe.datetime.month_start(), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date",
			default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "activity", label: __("Document Type"), fieldtype: "Select", reqd: 1,
			options: ["Purchase Invoices", "Sales Invoices", "Journal Entries", "Accounting Entries",
				"Payment Entries", "Expense Claims"],
			default: "Purchase Invoices" },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: ["", "submitted", "draft"] },
		{ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project" },
		{ fieldname: "accountant", label: __("Accountant"), fieldtype: "Link", options: "User",
			get_query: () => ({ query: "custom_addons.accounts_kpi.scope.get_team_users_query" }) },
	],
};
