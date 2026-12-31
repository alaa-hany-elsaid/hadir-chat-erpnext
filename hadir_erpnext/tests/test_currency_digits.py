"""Bench test: a payment's amount is read with the decimals Hadir says it used (currency_digits, owner 2026-12-31),
never this site's own; a payment without it is refused before anything is read or written."""

import frappe
from frappe.tests.utils import FrappeTestCase

from hadir_erpnext import money


class TestCurrencyDigits(FrappeTestCase):
	def test_missing_or_bad_digits_are_refused_first(self):
		for bad in (None, "", "two", -1, 7):
			with self.assertRaises(money.Refused) as e:
				money.record_payment(
					"ACC-SINV-NONE", 10000, currency="SAR", currency_digits=bad, external_ref="HADIR-T"
				)
			self.assertEqual(e.exception.code, "currency_digits_required")

	def test_amounts_follow_the_given_digits(self):
		self.assertEqual(money._from_minor(10000, 2), 100.0)  # SAR, IQD, LYD at 2
		self.assertEqual(money._from_minor(100500, 3), 100.5)  # KWD
		self.assertEqual(money._from_minor(100, 0), 100.0)  # JPY
		self.assertEqual(money._minor(100.5, 3), 100500)
		self.assertEqual(money._minor(100, 0), 100)
		self.assertEqual(money.digits_of("3"), 3)

	def test_the_frozen_period_is_read_on_this_version(self):
		"""ERPNext 16 moved «Accounts Frozen Till» to the Company; reading the 15 field there refused every payment."""
		company = frappe.get_all("Company", pluck="name", limit=1)
		if not company:
			self.skipTest("no company on this site")
		self.assertFalse(money._frozen(company[0], "2999-01-01"))

	def test_the_payment_entry_hook_never_blocks_what_it_does_not_judge(self):
		"""Frappe 16 reads a controller hook's None as a denial: the hook answers True («no objection») for every
		permission type but the automation user's cancel."""
		from hadir_erpnext import permissions

		doc = frappe._dict(doctype="Payment Entry", reference_no="BANK-1")
		for ptype in ("read", "create", "write", "submit", "cancel"):
			self.assertIs(permissions.payment_entry(doc, ptype, "Administrator"), permissions._no_objection())

	def test_another_apps_refusal_always_wins(self):
		"""Owner, 2026-12-31: our hook only narrows. With a second app whose hook refuses, the Payment Entry is refused
		on Frappe 15 (first answer that is not None wins) and on 16 (every hook is asked)."""
		from unittest.mock import patch

		import frappe.permissions as fp

		def refuser(doc, ptype=None, user=None, debug=False):
			return False

		doc = frappe.get_doc({"doctype": "Payment Entry", "reference_no": "BANK-1"})
		ours = "hadir_erpnext.permissions.payment_entry"
		real_hooks = frappe.get_hooks

		def hooks(name=None, *args, **kwargs):
			if name == "has_permission":
				return {"Payment Entry": [ours, "other_app.refuse"]}
			return real_hooks(name, *args, **kwargs)

		real_call = frappe.call

		def call(fn, *args, **kwargs):
			return refuser(**kwargs) if fn == "other_app.refuse" else real_call(fn, *args, **kwargs)

		with patch.object(frappe, "get_hooks", hooks), patch.object(frappe, "call", call):
			for order in ([ours, "other_app.refuse"], ["other_app.refuse", ours]):
				with patch.object(
					frappe,
					"get_hooks",
					lambda name=None, *a, _o=order, **k: {"Payment Entry": _o}
					if name == "has_permission"
					else real_hooks(name, *a, **k),
				):
					self.assertFalse(fp.has_controller_permissions(doc, "create", "Administrator"), order)
