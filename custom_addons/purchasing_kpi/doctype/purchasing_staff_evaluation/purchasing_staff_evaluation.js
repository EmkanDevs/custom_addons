frappe.ui.form.on("Purchasing Staff Evaluation", {
	setup(frm) {
		frm.set_query("buyer", () => ({ query: "custom_addons.purchasing_kpi.scope.get_team_users_query" }));
	},

	refresh(frm) {
		// The questions come from Settings and fix the score, so rows cannot be added or removed.
		frm.set_df_property("ratings", "cannot_add_rows", 1);
		frm.set_df_property("ratings", "cannot_delete_rows", 1);
		if (frm.is_new()) frm.trigger("load_questions");
	},

	// A new form has no server onload, so fetch the active questions and fill the table.
	load_questions(frm) {
		if ((frm.doc.ratings || []).some((r) => r.question)) return;
		frappe
			.xcall("custom_addons.purchasing_kpi.doctype.purchasing_staff_evaluation.purchasing_staff_evaluation.get_active_questions")
			.then((questions) => {
				frm.clear_table("ratings");
				questions.forEach((question) => frm.add_child("ratings", { question }));
				frm.refresh_field("ratings");
			});
	},
});
