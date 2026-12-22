"""Keep GL Entry.against in step when a Supplier or Customer is merged or renamed.

GL Entry.against is a Text field, not a Link, so Frappe's merge does not update it.
It can hold a party ID (SUP-0001), a party name (from Payment and Journal Entries),
or a comma separated list of values.

Journal Entry Account.against_account is the same kind of Text field, and a Journal
Entry writes it into GL Entry.against when it is reposted. Both are updated here.
"""

import re

import frappe

NAME_FIELD = {"Supplier": "supplier_name", "Customer": "customer_name"}
TEXT_FIELDS = (("GL Entry", "against"), ("Journal Entry Account", "against_account"))


def before_rename(doc, method, old, new, merge=False):
	# The old record is deleted by a merge, so keep its display name for after_rename.
	if merge:
		names = frappe.flags.setdefault("party_merge_old_names", {})
		names[(doc.doctype, old)] = doc.get(NAME_FIELD[doc.doctype])


def after_rename(doc, method, old, new, merge=False):
	replace_against_text(old, new)

	if not merge:
		return

	old_name = frappe.flags.get("party_merge_old_names", {}).pop((doc.doctype, old), None)
	new_name = doc.get(NAME_FIELD[doc.doctype])
	if old_name and new_name and old_name != new_name and not name_in_use(doc.doctype, old, old_name):
		replace_against_text(old_name, new_name)


def name_in_use(doctype, old, name):
	"""True if another Supplier or Customer carries this display name, so it is not safe to replace.

	Frappe deletes the merged record only after after_rename, so the old record is excluded here.
	"""
	for dt, field in NAME_FIELD.items():
		filters = {field: name}
		if dt == doctype:
			filters["name"] = ["!=", old]
		if frappe.db.exists(dt, filters):
			return True
	return False


def replace_against_text(old, new):
	"""Replace `old` with `new` in the against text of GL Entry and Journal Entry Account.

	Matches a whole value or one item of a comma separated list.
	Also usable from a console or patch to clean up merges done earlier.
	Returns the number of rows changed.
	"""
	if not old or not new or old == new:
		return 0

	return sum(replace_in_field(doctype, field, old, new) for doctype, field in TEXT_FIELDS)


def replace_in_field(doctype, field, old, new):
	table = f"`tab{doctype}`"
	frappe.db.sql(f"update {table} set {field}=%s where {field}=%s", (new, old))
	changed = frappe.db.sql("select row_count()")[0][0]

	item = re.compile(r"(^|,\s*)" + re.escape(old) + r"(?=\s*,|$)")
	like = "%" + old.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
	rows = frappe.db.sql(
		f"select name, {field} as value from {table} where {field} like %s and {field} != %s",
		(like, new),
		as_dict=True,
	)
	for row in rows:
		updated = item.sub(lambda m: m.group(1) + new, row.value)
		if updated != row.value:
			frappe.db.sql(f"update {table} set {field}=%s where name=%s", (updated, row.name))
			changed += 1
	return changed
