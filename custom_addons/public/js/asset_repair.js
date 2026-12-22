// Automatic Asset Repair from Material Issue: Desk behaviour.
// The server recomputes every value on save. This file only keeps the form tidy
// and gives a preview of the cost before saving.

frappe.ui.form.on("Asset Repair", {
	refresh(frm) {
		add_ledger_button(frm);

		const grid = frm.fields_dict.custom_material_issue_details?.grid;
		if (!grid) return;

		// Links are written by the server only: no add, delete, reorder or edit.
		grid.cannot_add_rows = true;
		grid.cannot_delete_rows = true;
		grid.static_rows = true;
		grid.refresh();

		// One click on a link opens the Stock Entry, instead of the row panel first.
		// Capture phase, so it runs before the grid row's own click handler.
		const wrapper = grid.wrapper[0];
		if (!wrapper.issue_link_bound) {
			wrapper.issue_link_bound = true;
			wrapper.addEventListener(
				"click",
				(e) => {
					const link = e.target.closest(".data-row a[data-doctype]");
					if (!link) return;
					e.preventDefault();
					e.stopPropagation();
					frappe.set_route("Form", link.dataset.doctype, link.dataset.name);
				},
				true
			);
		}
	},

	// Native code sets Repair Cost to the invoice amount when a Purchase Invoice is
	// picked or cleared. On an automatic repair that amount is the Service Cost,
	// and Repair Cost is spare parts plus service.
	repair_cost(frm) {
		if (!frm.doc.custom_from_material_issue) return;

		const parts = flt(frm.doc.custom_total_spare_parts_cost);
		if (flt(frm.doc.repair_cost) === parts + flt(frm.doc.custom_service_cost)) return;

		frm.doc.custom_service_cost = flt(frm.doc.repair_cost);
		frm.refresh_field("custom_service_cost");
		frm.set_value("repair_cost", parts + frm.doc.custom_service_cost);
	},
});

// The native "Accounting Ledger" button filters on the Asset Repair itself, which posts
// nothing on an automatic repair. The cost is posted by its Material Issues and its
// Purchase Invoice, so the button shows the GL Entries of those documents instead.
function add_ledger_button(frm) {
	if (!frm.doc.custom_from_material_issue || frm.is_new()) return;

	const vouchers = (frm.doc.custom_material_issue_details || []).map((row) => row.stock_entry);
	if (frm.doc.purchase_invoice) vouchers.push(frm.doc.purchase_invoice);
	if (!vouchers.length) return;

	frm.remove_custom_button(__("Accounting Ledger"), __("View"));
	frm.add_custom_button(
		__("Accounting Ledger"),
		() => {
			frappe.route_options = {
				voucher_no: ["in", vouchers],
				is_cancelled: 0,
			};
			frappe.set_route("List", "GL Entry", "Report");
		},
		__("View")
	);
}
