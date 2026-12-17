import frappe
from frappe import _
from custom_addons.custom_addons.override.journal_entry import (
	get_required_party_type,
	is_party_allowed_on_account,
	throw_party_not_allowed,
)


def before_validate(doc, method=None):
	for row in doc.get("accounts") or []:
		required_type = get_required_party_type(row.account)
		if required_type and not row.party_type:
			row.party_type = required_type


def validate(doc, method=None):
	validate_party_on_account_type(doc)
	for d in doc.get("accounts") or []:
		required_type = get_required_party_type(d.account)
		if not required_type:
			continue
		if d.party_type != required_type:
			frappe.throw(
				_("Row {0}: Party Type must be '{1}' for account {2}").format(
					d.idx, required_type, d.account
				)
			)
		if not d.party:
			frappe.throw(
				_("Row {0}: Party Type and Party are mandatory for account {1}").format(d.idx, d.account)
			)


def validate_party_on_account_type(doc):
	"""Block Party Type / Party on rows whose account is not Receivable, Payable or Equity,
	including accounts with a blank Account Type (not checked by core ERPNext v15)."""
	for d in doc.get("accounts") or []:
		if not (d.party_type or d.party):
			continue
		if not is_party_allowed_on_account(d.account, d.party_type, d.reference_type):
			throw_party_not_allowed(d.account, d.idx)
