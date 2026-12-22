# Copyright (c) 2026, info@finbyz.tech and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class RepairMaterialIssue(Document):
	"""One visible link per source Material Issue on an Asset Repair.

	Rows are written only by the server, see asset_repair.repair.sync_material_issue_rows.
	"""

	pass
