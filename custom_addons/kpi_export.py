"""Excel exports of the staff performance pages, built in a background job.

A big workbook can take longer than a web request may run, so the page queues the build and
downloads the file when the job reports it is ready. The job runs as the user who asked, so the
workbook follows that user's permission scope, the same as the screen.
"""
import frappe
from frappe import _
from frappe.utils import add_days, now_datetime

READY_EVENT = "kpi_export_ready"
FAILED_EVENT = "kpi_export_failed"
# Ready files are private to the user. Older ones are removed the next time that user exports.
KEEP_DAYS = 1
FILE_NAME_PATTERN = "%Staff_Performance_%.xlsx"


def start(page, build, filters):
	"""Queue the workbook for the current user.

	`page` names the page in the realtime messages. `build` is the dotted path of a
	`(filters) -> (file name, xlsx bytes)` function. Returns `queued: False` when the same
	user's export for this page is still running.
	"""
	job = frappe.enqueue(
		"custom_addons.kpi_export.run",
		queue="long",
		timeout=1500,
		job_id=f"kpi_export::{page}::{frappe.session.user}",
		deduplicate=True,
		page=page,
		build=build,
		filters=filters,
	)
	return {"queued": bool(job)}


def run(page, build, filters):
	"""Background job: build the workbook, save it as a private file and tell the user's browser."""
	user = frappe.session.user
	try:
		file_name, content = frappe.get_attr(build)(filters)
		_remove_old_exports(user)
		file = frappe.get_doc(
			{"doctype": "File", "file_name": file_name, "is_private": 1, "content": content}
		).insert(ignore_permissions=True)
		_notify(user, file)
	except Exception:
		frappe.db.rollback()
		frappe.log_error(f"Staff performance Excel export failed ({page})")
		frappe.publish_realtime(FAILED_EVENT, {"page": page}, user=user)
		return
	frappe.publish_realtime(
		READY_EVENT,
		{"page": page, "file_name": file.file_name, "file_url": file.file_url},
		user=user,
		after_commit=True,
	)


def _notify(user, file):
	"""A bell notification, so the file can be found again after leaving the page."""
	frappe.get_doc(
		{
			"doctype": "Notification Log",
			"for_user": user,
			"from_user": user,
			"type": "Alert",
			"subject": _("Your Excel file {0} is ready to download.").format(frappe.bold(file.file_name)),
			"document_type": "File",
			"document_name": file.name,
		}
	).insert(ignore_permissions=True)


def _remove_old_exports(user):
	old = frappe.get_all(
		"File",
		filters={
			"owner": user,
			"is_private": 1,
			"attached_to_doctype": ["is", "not set"],
			"file_name": ["like", FILE_NAME_PATTERN],
			"creation": ["<", add_days(now_datetime(), -KEEP_DAYS)],
		},
		pluck="name",
	)
	if not old:
		return
	frappe.db.delete("Notification Log", {"document_type": "File", "document_name": ("in", old)})
	for name in old:
		frappe.delete_doc("File", name, ignore_permissions=True)
