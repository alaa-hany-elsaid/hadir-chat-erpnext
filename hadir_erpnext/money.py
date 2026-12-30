"""Money writes for Hadir's automation user (E11 bank payments, Session 4 review 2026-12-30), the ERPNext twin of the
Odoo module's hadir_money: one locked transaction per call, the payment reference looked up under the lock, coded
refusals, and nothing written when refused.

	record_payment(...)   one Payment Entry on one submitted customer invoice, never more than is open
	cancel_payment(ref)   cancels only the Payment Entry with that HADIR- reference
"""

import frappe
from frappe.utils import flt, getdate, nowdate

HADIR_PREFIX = "HADIR-"
MINOR3 = {"BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"}


class Refused(Exception):
	def __init__(self, code, message):
		super().__init__(f"{code}: {message}")
		self.code = code
		self.message = message


def _digits(currency):
	return 3 if currency in MINOR3 else 2


def _minor(amount, currency):
	return round(flt(amount) * 10 ** _digits(currency))


def _from_minor(amount_minor, currency):
	return flt(amount_minor) / 10 ** _digits(currency)


def _lock(doctype, name):
	frappe.db.sql(f"select name from `tab{doctype}` where name = %s for update", name)


def _existing(external_ref):
	"""A locking read: under MariaDB's REPEATABLE READ a plain read could miss an entry committed while we waited."""
	row = frappe.db.sql(
		"""select name from `tabPayment Entry` where hadir_external_ref = %s and docstatus = 1 limit 1 for update""",
		external_ref,
	)
	return row[0][0] if row else None


def _bank_account(company, currency):
	"""The company's default bank account when it is in the payment's currency, else the first bank account that is.
	Never one in another currency: received_amount would be booked in the wrong money."""
	default = frappe.get_cached_value("Company", company, "default_bank_account")
	if default and frappe.db.get_value("Account", default, "account_currency") == currency:
		return default
	return frappe.db.get_value(
		"Account",
		{"company": company, "account_type": "Bank", "is_group": 0, "disabled": 0, "account_currency": currency},
		"name",
	)


def _frozen(company, date):
	"""«Accounts Frozen Till» (Accounts Settings) applies to everyone but the role it names."""
	till = frappe.db.get_single_value("Accounts Settings", "acc_frozen_upto")
	if not till or getdate(date) > getdate(till):
		return False
	role = frappe.db.get_single_value("Accounts Settings", "frozen_accounts_modifier")
	return not (role and role in frappe.get_roles())


def answer(pe, inv, duplicate):
	inv.reload()
	return {"payment_id": pe.name, "payment_name": pe.name, "invoice": inv.name, "invoice_id": inv.name,
	        "amount_minor": _minor(pe.paid_amount, inv.currency), "currency": inv.currency,
	        "outstanding_minor": _minor(inv.outstanding_amount, inv.currency), "payment_state": inv.status,
	        "duplicate": duplicate}


def record_payment(invoice, amount_minor, currency=None, payment_date=None, external_ref=None, allow_partial=True,
                   mode_of_payment=None, reference_no=None, reference_date=None):
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	if not invoice or not frappe.db.exists("Sales Invoice", invoice):
		raise Refused("not_found", "No submitted customer invoice with that name.")
	# The lock first, then every read: a call that waited for another sees that one's payment.
	_lock("Sales Invoice", invoice)
	inv = frappe.get_doc("Sales Invoice", invoice)
	inv.check_permission("read")
	if inv.docstatus != 1 or inv.is_return:
		raise Refused("not_found", "No submitted customer invoice with that name.")
	if currency and currency != inv.currency:
		raise Refused("currency_mismatch", "The payment must be in the invoice's currency.")
	if (inv.get("party_account_currency") or inv.currency) != inv.currency:
		# outstanding_amount is then in the party account's currency, not the invoice's.
		raise Refused("currency_mismatch", "The customer's account is in another currency than the invoice.")
	ref = (external_ref or "")[:140]
	if ref:
		found = _existing(ref)
		if found:
			return answer(frappe.get_doc("Payment Entry", found), inv, True)
	amount = _from_minor(amount_minor, inv.currency)
	open_amount = flt(inv.outstanding_amount)
	half = 10 ** -_digits(inv.currency) / 2
	if amount <= 0 or amount > open_amount + half:
		raise Refused("invalid_amount", "The amount must be above zero and at most the outstanding amount.")
	if allow_partial is False and abs(amount - open_amount) > half:
		raise Refused("invalid_amount", "This payment must close the invoice.")
	date = payment_date or nowdate()
	if _frozen(inv.company, date):
		raise Refused("period_closed", "That date is in a frozen accounting period.")
	bank = None
	if not mode_of_payment:
		bank = _bank_account(inv.company, inv.currency)
		if not bank:
			raise Refused("no_account", f"The company has no bank account in {inv.currency}.")
	pe = get_payment_entry("Sales Invoice", inv.name, party_amount=amount, bank_account=bank)
	if mode_of_payment:
		pe.mode_of_payment = mode_of_payment
	if frappe.db.get_value("Account", pe.paid_to, "account_currency") != inv.currency:
		raise Refused("no_account", f"The payment account is not in {inv.currency}.")
	pe.paid_amount = pe.received_amount = amount
	for row in pe.references:
		row.allocated_amount = amount
	pe.posting_date = date
	pe.reference_no = reference_no or ref or inv.name
	pe.reference_date = reference_date or date
	if ref:
		pe.hadir_external_ref = ref
	try:
		pe.insert()
		pe.submit()
	except Exception as e:  # noqa: BLE001 -- the period checks raise their own classes; the caller rolls back
		text = f"{type(e).__name__} {e}".lower()
		if "closed" in text or "frozen" in text:
			raise Refused("period_closed", "That date is in a closed or frozen accounting period.") from None
		raise
	return answer(pe, inv, False)


def cancel_payment(external_ref):
	"""Cancel the Payment Entry Hadir made under this HADIR- reference, and only that one. Already cancelled: fine."""
	ref = (external_ref or "")[:140]
	if not ref.startswith(HADIR_PREFIX):
		raise Refused("memo_not_hadir", "The reference must start with HADIR-.")
	row = frappe.db.sql(
		"""select name, docstatus from `tabPayment Entry` where hadir_external_ref = %s order by docstatus desc,
		   creation desc limit 1 for update""",
		ref,
	)
	if not row:
		raise Refused("not_found", "No payment with that reference.")
	name, docstatus = row[0]
	if docstatus == 2:
		return {"payment_id": name, "cancelled": True, "already": True}
	if docstatus == 0:
		frappe.delete_doc("Payment Entry", name, ignore_permissions=True)
		return {"payment_id": name, "cancelled": True, "already": False}
	pe = frappe.get_doc("Payment Entry", name)
	if _frozen(pe.company, pe.posting_date):
		raise Refused("period_closed", "The payment is in a frozen accounting period.")
	pe.flags.ignore_permissions = True  # the bot holds no cancel right on Payment Entry: only this path cancels
	pe.cancel()
	return {"payment_id": name, "cancelled": True, "already": False}
