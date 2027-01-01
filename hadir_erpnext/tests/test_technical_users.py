"""Bench test: the app's technical users have an address Frappe 16 accepts, and a site paired before keeps its users
under their old names (renaming would break their keys)."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import validate_email_address

from hadir_erpnext import pairing


class TestTechnicalUsers(FrappeTestCase):
	def test_new_addresses_are_valid_emails(self):
		for user in (pairing.AI_USER, pairing.BOT_USER):
			self.assertEqual(validate_email_address(user, throw=False), user)

	def test_a_site_paired_before_keeps_its_names(self):
		had_legacy = frappe.db.exists("User", pairing.LEGACY_BOT_USER)
		if had_legacy:
			self.assertEqual(pairing.bot_user_name(), pairing.LEGACY_BOT_USER)
		else:
			self.assertEqual(pairing.bot_user_name(), pairing.BOT_USER)
		self.assertTrue(pairing.is_bot(pairing.BOT_USER) and pairing.is_bot(pairing.LEGACY_BOT_USER))
		self.assertFalse(pairing.is_bot("someone@example.com"))
		self.assertTrue({pairing.LEGACY_AI_USER, pairing.LEGACY_BOT_USER} <= pairing.SKIP_USERS)


class TestReinstall(FrappeTestCase):
	"""Session 4, 2026-12-31: install, uninstall, install, pair: the app refused its own users."""

	def test_a_reinstall_takes_back_its_own_users(self):
		ai = pairing._ai_user()
		pairing.before_uninstall()
		self.assertFalse(frappe.db.get_value("User", ai, "enabled"))
		# The uninstall drops the app's tables, «Hadir Member Key» with them.
		frappe.db.delete("Hadir Member Key", {"user": ai})
		self.assertEqual(pairing._ai_user(), ai)
		self.assertTrue(frappe.db.get_value("User", ai, "enabled"))

	def test_someone_elses_user_is_still_refused(self):
		email = "hadir-someone-else@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": "Else", "send_welcome_email": 0}
			).insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			pairing._technical_user(email, "Else", [], "ai")
