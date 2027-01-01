"""Money writes for Hadir's automation user (E11 bank payments, Session 4 review 2026-12-30), the ERPNext twin of the
Odoo module's hadir_money: one locked transaction per call, the payment reference looked up under the lock, coded
refusals, and nothing written when refused.

	record_payment(...)   one Payment Entry on one submitted customer invoice, never more than is open
	cancel_payment(ref)   cancels only the Payment Entry with that HADIR- reference
"""

import frappe
from frappe.utils import flt, getdate, nowdate

HADIR_PREFIX = "HADIR-"


class Refused(Exception):
	def __init__(self, code, message):
		super().__init__(f"{code}: {message}")
		self.code = code
		self.message = message


def digits_of(currency_digits):
	"""The decimals Hadir used to make amount_minor (owner, 2026-12-31: amounts carry their decimals). Required: a payment
	without it is refused, so an amount is never read with the wrong number of decimals."""
	if currency_digits in (None, ""):
		raise Refused(
			"currency_digits_required",
			"The payment must say how many decimals its amount has (currency_digits).",
		)
	try:
		d = int(currency_digits)
	except (TypeError, ValueError):
		raise Refused("currency_digits_required", "currency_digits must be a whole number.") from None
	if not 0 <= d <= 6:
		raise Refused("currency_digits_required", "currency_digits must be between 0 and 6.")
	return d


def _minor(amount, digits):
	return round(flt(amount) * 10**digits)


def _from_minor(amount_minor, digits):
	return flt(amount_minor) / 10**digits


def _lock(doctype, name):
	"""A locking read of one row (SELECT ... FOR UPDATE), through Frappe's own query builder."""
	frappe.db.get_value(doctype, name, "name", for_update=True)


def _entries(external_ref):
	"""Every entry of a reference, live first (submitted, then draft, then cancelled). A locking read: under MariaDB's
	REPEATABLE READ a plain read could miss an entry committed while we waited."""
	return frappe.db.sql(
		"""select name, docstatus from `tabPayment Entry` where hadir_external_ref = %s
		   order by field(docstatus, 1, 0, 2), creation desc for update""",
		external_ref,
	)


def _bank_account(company, currency):
	"""The company's default bank account when it is in the payment's currency, else the first bank account that is.
	Never one in another currency: received_amount would be booked in the wrong money."""
	default = frappe.get_cached_value("Company", company, "default_bank_account")
	if default and frappe.db.get_value("Account", default, "account_currency") == currency:
		return default
	return frappe.db.get_value(
		"Account",
		{
			"company": company,
			"account_type": "Bank",
			"is_group": 0,
			"disabled": 0,
			"account_currency": currency,
		},
		"name",
	)


def _frozen(company, date):
	"""«Accounts Frozen Till» applies to everyone but the role it names. ERPNext 16 keeps both on the Company
	(accounts_frozen_till_date, role_allowed_for_frozen_entries); 15 on Accounts Settings (acc_frozen_upto,
	frozen_accounts_modifier). Found in the final round: reading the 15 field on 16 refused every payment."""
	if frappe.get_meta("Company").has_field("accounts_frozen_till_date"):
		till, role = frappe.db.get_value(
			"Company", company, ["accounts_frozen_till_date", "role_allowed_for_frozen_entries"]
		)
	else:
		till = frappe.db.get_single_value("Accounts Settings", "acc_frozen_upto")
		role = frappe.db.get_single_value("Accounts Settings", "frozen_accounts_modifier")
	if not till or getdate(date) > getdate(till):
		return False
	return not (role and role in frappe.get_roles())


def answer(pe, inv, duplicate, digits):
	inv.reload()
	return {
		"payment_id": pe.name,
		"payment_name": pe.name,
		"invoice": inv.name,
		"invoice_id": inv.name,
		"amount_minor": _minor(pe.paid_amount, digits),
		"currency": inv.currency,
		"currency_digits": digits,
		"outstanding_minor": _minor(inv.outstanding_amount, digits),
		"payment_state": inv.status,
		"duplicate": duplicate,
	}


def record_payment(
	invoice,
	amount_minor,
	currency=None,
	currency_digits=None,
	payment_date=None,
	external_ref=None,
	allow_partial=True,
	mode_of_payment=None,
	reference_no=None,
	reference_date=None,
	payment_account=None,
):
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	digits = digits_of(currency_digits)
	if not invoice or not frappe.db.exists("Sales Invoice", invoice):
		raise Refused("not_found", "No submitted customer invoice with that name.")
	# The lock first, then every read: a call that waited for another sees that one's payment.
	_lock("Sales Invoice", invoice)
	inv = frappe.get_doc(
		"Sales Invoice", invoice, for_update=True
	)  # the latest row, not the transaction's snapshot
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
		rows = _entries(ref)
		if rows and rows[0][1] == 1:
			return answer(frappe.get_doc("Payment Entry", rows[0][0]), inv, True, digits)
		if rows and rows[0][1] == 2:
			# The merchant cancelled our entry on purpose: never booked again under the same reference (an undo on
			# Hadir's side makes the next try a new reference).
			raise Refused("cancelled_before", "The payment with this reference was cancelled in ERPNext.")
		for name, docstatus in rows:
			if docstatus == 0:  # a draft a failed submit left: removed, then booked once below
				frappe.delete_doc("Payment Entry", name, ignore_permissions=True)
	amount = _from_minor(amount_minor, digits)
	open_amount = flt(inv.outstanding_amount)
	half = 10**-digits / 2
	if amount <= 0 or amount > open_amount + half:
		raise Refused("invalid_amount", "The amount must be above zero and at most the outstanding amount.")
	if allow_partial is False and abs(amount - open_amount) > half:
		raise Refused("invalid_amount", "This payment must close the invoice.")
	date = payment_date or nowdate()
	if _frozen(inv.company, date):
		raise Refused("period_closed", "That date is in a frozen accounting period.")
	bank = None
	if payment_account:
		# The merchant's own choice (Hadir's settings): this company's, in the invoice's currency, a ledger account.
		acc = frappe.db.get_value(
			"Account", payment_account, ["company", "account_currency", "is_group", "disabled"], as_dict=True
		)
		if (
			not acc
			or acc.company != inv.company
			or acc.account_currency != inv.currency
			or acc.is_group
			or acc.disabled
		):
			raise Refused(
				"no_account", f"That payment account is not one of this company's in {inv.currency}."
			)
		bank = payment_account
	elif not mode_of_payment:
		bank = _bank_account(inv.company, inv.currency)
		if not bank:
			raise Refused("no_account", f"The company has no bank account in {inv.currency}.")
	pe = get_payment_entry("Sales Invoice", inv.name, party_amount=amount, bank_account=bank)
	if mode_of_payment:
		pe.mode_of_payment = mode_of_payment
		if bank:
			pe.paid_to = bank  # the chosen account wins over the mode's default
	if frappe.db.get_value("Account", pe.paid_to, "account_currency") != inv.currency:
		raise Refused("no_account", f"The payment account is not in {inv.currency}.")
	pe.paid_amount = pe.received_amount = amount
	for row in pe.references:
		row.allocated_amount = amount
	pe.posting_date = date
	if inv.currency != frappe.get_cached_value("Company", inv.company, "default_currency"):
		# Booked at the invoice's own rate: Hadir does not know the bank's, and another rate makes ERPNext post an
		# exchange gain/loss Journal Entry that the automation user may not (and should not) make. The account stays
		# in the invoice's currency, so the amount is exact; the merchant books any rate difference themselves.
		pe.source_exchange_rate = pe.target_exchange_rate = inv.conversion_rate
	pe.reference_no = reference_no or ref or inv.name
	pe.reference_date = reference_date or date
	if ref:
		pe.hadir_external_ref = ref
	try:
		pe.insert()
		pe.submit()
	except Exception as e:  # the period checks raise their own classes; the caller rolls back
		text = f"{type(e).__name__} {e}".lower()
		if "closed" in text or "frozen" in text:
			raise Refused("period_closed", "That date is in a closed or frozen accounting period.") from None
		raise
	return answer(pe, inv, False, digits)


def cancel_payment(external_ref):
	"""Cancel the Payment Entry Hadir made under this HADIR- reference, and only that one. Already cancelled: fine."""
	ref = (external_ref or "")[:140]
	if not ref.startswith(HADIR_PREFIX):
		raise Refused("memo_not_hadir", "The reference must start with HADIR-.")
	rows = _entries(ref)  # live first: a cancelled entry never hides a live one of the same reference
	if not rows:
		raise Refused("not_found", "No payment with that reference.")
	name, docstatus = rows[0]
	if docstatus == 2:
		return {"payment_id": name, "cancelled": True, "already": True}
	if docstatus == 0:
		frappe.delete_doc("Payment Entry", name, ignore_permissions=True)
		return {"payment_id": name, "cancelled": True, "already": False}
	pe = frappe.get_doc("Payment Entry", name)
	if _frozen(pe.company, pe.posting_date):
		raise Refused("period_closed", "The payment is in a frozen accounting period.")
	pe.flags.ignore_permissions = (
		True  # the bot holds no cancel right on Payment Entry: only this path cancels
	)
	pe.cancel()
	return {"payment_id": name, "cancelled": True, "already": False}
