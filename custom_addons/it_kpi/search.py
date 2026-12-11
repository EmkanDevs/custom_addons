"""Text search for the record lists.

Every typed word must match somewhere in the row, in any of the columns the list names,
ignoring case. A list adds the SQL from `clause` to its own WHERE, so the search narrows
whatever the list already shows (period, user, project, scope) and paging stays correct.
"""

MAX_WORDS = 5
MAX_WORD_LENGTH = 60
TOKEN = "@P@"


def words(text):
	"""Up to five words from what was typed. Wildcard characters are escaped, so they match themselves."""
	typed = [w[:MAX_WORD_LENGTH] for w in str(text or "").split()][:MAX_WORDS]
	return [w.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") for w in typed]


def clause(text, predicates, params):
	"""SQL to join with AND. Each predicate holds `@P@` where the word goes. Fills `params`.

	No words gives "1 = 1", so a list can always add the result.
	"""
	parts = []
	for i, word in enumerate(words(text)):
		key = f"search_{i}"
		params[key] = f"%{word}%"
		parts.append("(" + " OR ".join(p.replace(TOKEN, f"%({key})s") for p in predicates) + ")")
	return " AND ".join(parts) or "1 = 1"


def assignee_predicate(doctype, name_column):
	"""True when someone assigned to the record has a matching name or user id."""
	return (
		"EXISTS (SELECT 1 FROM `tabToDo` td JOIN `tabUser` u ON u.name = td.allocated_to "
		f"WHERE td.reference_type = '{doctype}' AND td.reference_name = {name_column} "
		"AND td.status != 'Cancelled' AND (u.full_name LIKE @P@ OR td.allocated_to LIKE @P@))"
	)
