import frappe
from frappe import _
from erpnext.accounts.doctype.journal_entry.journal_entry import (
	get_account_details_and_party_type as orig_get_account_details_and_party_type,
)
import erpnext.accounts.party as party_module
import erpnext.accounts.doctype.gl_entry.gl_entry as gl_entry_module

PARTY_REQUIRED_FLAG = "custom_party_required_employee"  # Account: "Require Party in Journal Entry"
PARTY_TYPE_FIELD = "custom_required_party_type"  # Account: "Required Party Type"

# Account types that may carry a Party (same list ERPNext uses in validate_account_party_type)
PARTY_ACCOUNT_TYPES = ("Receivable", "Payable", "Equity")
# ERPNext's Invoice Discounting posts Customer rows that must keep their party
INVOICE_DISCOUNTING = "Invoice Discounting"


def get_required_party_type(account):
	"""Party Type Journal Entry rows must use for this account, or None when Party is
	optional. Driven entirely by the Account master (no hard-coded lists)."""
	if not account or not isinstance(account, str) or not getattr(frappe, "db", None):
		return None
	try:
		flag, party_type = frappe.get_cached_value(
			"Account", account.strip(), [PARTY_REQUIRED_FLAG, PARTY_TYPE_FIELD]
		) or (0, None)
	except Exception:
		return None
	return (party_type or "Employee") if flag else None


def is_employee_target_account(account):
	"""Kept for backward compatibility: True if Party is required for this account."""
	return bool(get_required_party_type(account))


def is_party_allowed_on_account(account, party_type=None, reference_type=None):
	"""True if a row on this account may carry a Party.

	Standard ERPNext v15 skips the check when the Account Type is blank (upstream issue
	frappe/erpnext#55863, fix PR #59640 not merged), so a party could sit on e.g. a
	SAMIF / bank / expense account and show in the General Ledger but not in Accounts
	Receivable. We also block blank Account Types, except:
	  - accounts flagged "Require Party in Journal Entry" (with their Required Party Type),
	  - rows linked to Invoice Discounting.
	"""
	if not account:
		return True
	if reference_type == INVOICE_DISCOUNTING:
		return True
	required_type = get_required_party_type(account)
	if required_type and (not party_type or party_type == required_type):
		return True
	account_type = frappe.get_cached_value("Account", account, "account_type")
	return account_type in PARTY_ACCOUNT_TYPES


def throw_party_not_allowed(account, row_idx=None):
	account_type = frappe.get_cached_value("Account", account, "account_type")
	prefix = _("Row {0}: ").format(row_idx) if row_idx else ""
	frappe.throw(
		prefix
		+ _(
			"Party Type and Party can only be set on Receivable, Payable or Equity accounts. "
			"Account {0} has Account Type {1}. Clear Party Type and Party on this row, "
			"or set the correct Account Type on the account."
		).format(frappe.bold(account), frappe.bold(account_type or _("(blank)"))),
		title=_("Party not allowed on this account"),
	)


@frappe.whitelist()
def get_party_required_accounts():
	"""{account: party_type} for every account that requires a Party (used by the form script)."""
	if not frappe.get_meta("Account").has_field(PARTY_REQUIRED_FLAG):
		return {}
	rows = frappe.get_all("Account", filters={PARTY_REQUIRED_FLAG: 1}, fields=["name", PARTY_TYPE_FIELD])
	return {r.name: (r.get(PARTY_TYPE_FIELD) or "Employee") for r in rows}


@frappe.whitelist()
def get_account_details_and_party_type(
	account, date, company, debit=None, credit=None, exchange_rate=None
):
	"""Override of erpnext's get_account_details_and_party_type.
	Sets party_type to the account's Required Party Type when one is configured.
	"""
	res = orig_get_account_details_and_party_type(
		account, date, company, debit=debit, credit=credit, exchange_rate=exchange_rate
	)
	required_type = get_required_party_type(account)
	if required_type:
		if not res:
			res = {}
		res["party_type"] = required_type
	elif res is not None and not is_party_allowed_on_account(account):
		# Account cannot carry a party: clear any party left on the row from a previous account
		res["party_type"] = ""
		res["party"] = ""

	return res


orig_validate_account_party_type = party_module.validate_account_party_type


def custom_validate_account_party_type(self):
	"""Monkey-patched validate_account_party_type (used by GL Entry):
	- allow the account's Required Party Type (e.g. Employee on loan / petty cash accounts),
	- also block a party on accounts with a blank Account Type (core skips them),
	  except Invoice Discounting entries and Repost Accounting Ledger runs (old posted
	  entries are re-created as they are; they are cleaned up separately after review).
	"""
	if self.is_cancelled:
		return

	if self.party_type and self.party and self.party_type == get_required_party_type(self.account):
		return

	if (
		self.party_type
		and self.party
		and not frappe.get_cached_value("Account", self.account, "account_type")
		and INVOICE_DISCOUNTING not in (self.voucher_type, self.against_voucher_type)
		and not frappe.flags.through_repost_accounting_ledger
	):
		throw_party_not_allowed(self.account)

	return orig_validate_account_party_type(self)


def apply_monkey_patches():
	party_module.validate_account_party_type = custom_validate_account_party_type
	gl_entry_module.validate_account_party_type = custom_validate_account_party_type
