"""Project names for display. The code (PRJ-2026-0051) stays the key for filters and clicks, the name is what people read."""
import frappe

# SQL for a search box: a typed word also matches the name of any project in a comma-joined project text.
# `{column}` is the text of projects of one row.
NAME_SEARCH = """EXISTS (SELECT 1 FROM `tabProject` pj WHERE pj.project_name LIKE @P@
	AND FIND_IN_SET(pj.name, REPLACE({column}, ', ', ',')))"""


def search_clause(column):
	return NAME_SEARCH.format(column=column)


def name_map(codes):
	"""Map each project code to its name. A code with no project record (or no name) maps to itself."""
	codes = {c for c in codes if c}
	if not codes:
		return {}
	found = frappe.get_all("Project", filters={"name": ["in", list(codes)]}, fields=["name", "project_name"])
	names = {r.name: (r.project_name or "").strip() or r.name for r in found}
	return {c: names.get(c, c) for c in codes}


def show_text(text, names):
	"""'PRJ-1, PRJ-2' -> 'Name one, Name two'."""
	if not text:
		return text
	return ", ".join(names.get(c, c) for c in str(text).split(", "))


def show_rows(rows, key="project"):
	"""Replace the codes in rows[i][key] with names."""
	names = name_map(c for r in rows for c in str(r.get(key) or "").split(", "))
	for r in rows:
		r[key] = show_text(r.get(key), names)


def label_rows(rows):
	"""Group rows: the code goes to `key` (what a click sends back), the name to `label` (what people read)."""
	names = name_map(r["label"] for r in rows)
	for r in rows:
		r["key"] = r["label"]
		r["label"] = names.get(r["label"], r["label"])
	return rows
