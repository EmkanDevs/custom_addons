// Drawer that shows a document summary without leaving the page.

class PuSidePanel {
	constructor() {
		// Visiting the page again must not stack a second drawer on the first.
		$(".pu-side-panel").remove();
		this.$el = $(`
			<div class="kpi-panel pu-side-panel">
				<div class="kpi-panel-head">
					<div class="kpi-panel-title"></div>
					<button class="btn btn-xs btn-default kpi-panel-close">${__("Close")}</button>
				</div>
				<div class="kpi-panel-body"></div>
			</div>
		`).appendTo(document.body);
		this.$el.find(".kpi-panel-close").on("click", () => this.close());
		// A click anywhere outside the drawer, the Escape key, or leaving the page closes it.
		// A click on another document link is left alone: it opens that document in the same drawer.
		$(document)
			.off(".pu_side_panel")
			.on("click.pu_side_panel", (e) => this.close_on_outside_click(e))
			.on("keydown.pu_side_panel", (e) => { if (e.key === "Escape") this.close(); })
			.on("page-change.pu_side_panel", () => this.close());
	}

	close_on_outside_click(e) {
		if (!this.$el.hasClass("open")) return;
		if ($(e.target).closest(".kpi-panel, .it-doc").length) return;
		this.close();
	}

	open_document(doctype, name) {
		this.show(name, `<div class="text-muted">${__("Loading...")}</div>`);
		frappe.xcall(PU_API + "get_document_summary", { doctype, name })
			.then((doc) => this.show(name, this.render_summary(doc)))
			.catch(() => this.close());
	}

	show(title, html) {
		this.$el.find(".kpi-panel-title").text(title);
		this.$el.find(".kpi-panel-body").html(html);
		this.$el.addClass("open");
	}

	close() {
		this.$el.removeClass("open");
	}

	render_summary(doc) {
		const e = PuUi.esc;
		const fields = [...(doc.status ? [[__("Status"), doc.status]] : []), [__("Created By"), doc.owner], ...doc.fields]
			.map(([k, v]) => `<div class="kpi-kv"><span>${e(k)}</span><b>${e(v)}</b></div>`)
			.join("");
		return `
			<a class="btn btn-primary btn-sm" target="_blank" rel="noopener"
				href="/app/${frappe.router.slug(doc.doctype)}/${encodeURIComponent(doc.name)}">${__("Open document")}</a>
			<div class="kpi-kvs">${fields}</div>
			${this.items_table(doc)}`;
	}

	items_table(doc) {
		// An empty child table shows nothing, not a header with no rows under it.
		if (!doc.columns.length || !doc.items.length) return "";
		const e = PuUi.esc;
		const head = doc.columns.map((c) => `<th>${e(c)}</th>`).join("");
		const body = doc.items.map((row) => `<tr>${row.map((v) => `<td>${e(v)}</td>`).join("")}</tr>`).join("");
		return `<div class="kpi-scroll"><table class="kpi-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
	}
}
