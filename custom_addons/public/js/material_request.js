const DEPT_MANDATORY_PROJECTS = [
	"Services Related to Operation and Production (Overhead)",
	"General and Administrative Expenses (G&A)",
];
const material_request_project_names = new Map();
const department_required_rows = new Map();

frappe.ui.form.on("Material Request", {
	setup(frm) {
		frm.set_query("department", "items", (doc, cdt, cdn) => {
			const row = locals[cdt][cdn];
			const project_name = DEPT_MANDATORY_PROJECTS.includes(row.project)
				? row.project : material_request_project_names.get(row.project);
			// Wait for the Project name before offering Department choices.
			if (row.project && typeof project_name !== "string") {
				return { filters: { name: ["=", ""] } };
			}
			return {
				filters: project_name === "Services Related to Operation and Production (Overhead)"
					? { custom_project: row.project } : {},
			};
		});
		$(frm.wrapper).on("grid-row-render.custom_addons_project_dimensions", (event, grid_row) => {
			if (grid_row.doc?.doctype === "Material Request Item") {
				set_row_department_requirement(frm, grid_row.doc);
			}
		});
	},
	refresh(frm) {
		(frm.doc.items || []).forEach(row => set_row_department_requirement(frm, row));
	},
	custom_project(frm) {
		return Promise.all((frm.doc.items || []).map(row =>
			frappe.model.set_value(row.doctype, row.name, "project", frm.doc.custom_project || "")
		));
	},

	async before_save(frm) {
		const missing = [];
		await Promise.all((frm.doc.items || []).map(async row => {
			if (!row.project && frm.doc.custom_project) {
				await frappe.model.set_value(row.doctype, row.name, "project", frm.doc.custom_project);
			}
			const required = await set_row_department_requirement(frm, row);
			if (required && !row.department) missing.push(row.idx);
		}));
		if (missing.length) {
			missing.sort((a, b) => a - b);
			frappe.throw(__("Department is mandatory for row(s): {0}", [missing.join(", ")]));
		}
		await Promise.all((frm.doc.items || []).map(row =>
			set_row_cost_center(row.doctype, row.name)
		));
	},
});

frappe.ui.form.on("Material Request Item", {
	async items_add(frm, cdt, cdn) {
		if (frm.doc.custom_project) {
			await frappe.model.set_value(cdt, cdn, "project", frm.doc.custom_project);
		}
		await set_row_department_requirement(frm, locals[cdt][cdn]);
		await set_row_cost_center(cdt, cdn);
	},
	async project(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const required = await set_row_department_requirement(frm, row);
		// A Department only belongs to G&A and Overhead projects.
		if (required === false && row.department) {
			await frappe.model.set_value(cdt, cdn, "department", "");
		}
		await set_row_cost_center(cdt, cdn);
	},
	items_remove(frm) {
		toggle_department_column(frm);
	},
	department(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		// The column can show for other rows, so reject a value typed here.
		if (row.department && department_required_rows.get(row.name) === false) {
			return frappe.model.set_value(cdt, cdn, "department", "");
		}
		return set_row_cost_center(cdt, cdn);
	},
	form_render(frm, cdt, cdn) {
		return set_row_department_requirement(frm, locals[cdt][cdn]);
	},
});

async function set_row_department_requirement(frm, row) {
	const project = row.project;
	const project_name = await get_material_request_project_name(project);
	if (locals[row.doctype]?.[row.name] !== row || row.project !== project) return;
	const required = DEPT_MANDATORY_PROJECTS.includes(project_name);
	// This docfield is a copy for this row only, so it hides the row form field.
	const df = frappe.meta.get_docfield(row.doctype, "department", row.name);
	if (df) {
		df.reqd = required ? 1 : 0;
		df.hidden = required ? 0 : 1;
	}
	department_required_rows.set(row.name, required);
	const grid_row = frm.fields_dict.items.grid.grid_rows_by_docname[row.name];
	if (grid_row) grid_row.toggle_reqd("department", required);
	grid_row?.grid_form?.layout?.refresh_dependency();
	grid_row?.grid_form?.fields_dict.department?.refresh();
	toggle_department_column(frm);
	return required;
}

function toggle_department_column(frm) {
	const grid = frm.fields_dict.items.grid;
	const show = (frm.doc.items || []).some(row => department_required_rows.get(row.name));
	// Change the column only when needed, so the grid refresh does not loop.
	if (Boolean(grid.get_docfield("department").hidden) === !show) return;
	grid.set_column_disp("department", show);
}

async function get_material_request_project_name(project) {
	if (!project || DEPT_MANDATORY_PROJECTS.includes(project)) {
		return Promise.resolve(project || "");
	}
	if (!material_request_project_names.has(project)) {
		const lookup = frappe.db.get_value("Project", project, "project_name")
			.then(r => {
				const project_name = r.message?.project_name || "";
				material_request_project_names.set(project, project_name);
				return project_name;
			})
			.catch(error => {
				material_request_project_names.delete(project);
				throw error;
			});
		material_request_project_names.set(project, lookup);
	}
	return material_request_project_names.get(project);
}

async function set_row_cost_center(cdt, cdn) {
	const row = locals[cdt][cdn];
	const { project, department } = row;
	let cost_center = "";
	if (department || project) {
		const { message } = await frappe.call({
			method: "custom_addons.custom_addons.doc_events.material_request_dimensions.get_row_cost_center",
			args: { project, department },
		});
		cost_center = message || "";
	}
	// Ignore a lookup that finished after the row changed or was deleted.
	if (locals[cdt]?.[cdn] !== row || row.project !== project || row.department !== department) return;
	await frappe.model.set_value(cdt, cdn, "cost_center", cost_center);
}
