"""Bench test (bench --site <test site> run-tests --app hadir_erpnext): installing the app keeps every
standard role's access, and «Hadir AI Read» can only read."""

import frappe
from frappe.tests.utils import FrappeTestCase

from hadir_erpnext.pairing import AI_DOCTYPES, AI_ROLE, setup_roles

STANDARD = {
	"Customer": "Sales User",
	"Sales Order": "Sales User",
	"Sales Invoice": "Accounts User",
	"Quotation": "Sales User",
	"Item": "Stock User",
	"Delivery Note": "Stock User",
}


class TestHadirPermissions(FrappeTestCase):
	def setUp(self):
		self.before = {dt: frappe.permissions.get_doctype_roles(dt) for dt in STANDARD}
		setup_roles()
		frappe.clear_cache()

	def test_standard_roles_keep_their_access(self):
		for doctype, role in STANDARD.items():
			roles = frappe.permissions.get_doctype_roles(doctype)
			self.assertIn(role, roles, f"{role} lost {doctype}")
			for old in self.before[doctype]:
				self.assertIn(old, roles, f"{old} lost {doctype}")

	def test_an_ordinary_sales_user_still_reads_customers_and_orders(self):
		email = "hadir-test-sales@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "Sales",
					"send_welcome_email": 0,
					"roles": [{"role": "Sales User"}],
				}
			).insert(ignore_permissions=True)
		for doctype in ("Customer", "Sales Order", "Quotation"):
			self.assertTrue(frappe.has_permission(doctype, "read", user=email), doctype)

	def test_the_ai_role_reads_and_nothing_else(self):
		for doctype in AI_DOCTYPES:
			if not frappe.db.exists("DocType", doctype):
				continue
			perm = frappe.db.get_value(
				"Custom DocPerm",
				{"parent": doctype, "role": AI_ROLE, "permlevel": 0},
				["read", "write", "create", "delete", "submit", "cancel"],
				as_dict=True,
			)
			self.assertTrue(perm and perm.read, doctype)
			self.assertFalse(any(perm[k] for k in ("write", "create", "delete", "submit", "cancel")), doctype)


class TestHadirRevoke(FrappeTestCase):
	"""after the app revokes a key, the old key and secret no longer sign in."""

	def test_the_old_key_is_refused_after_revoking(self):
		from frappe.core.doctype.user.user import generate_keys
		from frappe.utils.password import get_decrypted_password

		from hadir_erpnext.pairing import _revoke

		email = "hadir-test-revoke@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "Revoke",
					"send_welcome_email": 0,
					"roles": [{"role": "Sales User"}],
				}
			).insert(ignore_permissions=True)
		secret = generate_keys(email)["api_secret"]
		key = frappe.db.get_value("User", email, "api_key")
		# TEMPORARY diagnostic (CI only): what the fresh site holds right after generate_keys.
		print("S1DIAG frappe", frappe.__version__, "user_exists", bool(frappe.db.exists("User", email)),
			"auth_rows", frappe.db.sql("select count(*) from `__Auth` where doctype='User' and name=%s and fieldname='api_secret'", email)[0][0],
			"api_key_set", bool(key), "secret_len", len(secret), "session", frappe.session.user,
			"enc_key", bool(frappe.conf.get("encryption_key")), "in_test", frappe.flags.in_test)
		self.assertEqual(get_decrypted_password("User", email, "api_secret"), secret)

		_revoke(email)

		self.assertIsNone(get_decrypted_password("User", email, "api_secret", raise_exception=False))
		self.assertFalse(frappe.db.get_value("User", email, "api_key"))
		self.assertFalse(frappe.db.get_value("User", {"api_key": key}, "name"))
		# Frappe's own token check refuses the old pair.
		from frappe import auth as frappe_auth

		check = getattr(frappe_auth, "validate_api_key_secret", None)
		if check:
			frappe.set_user("Guest")
			with self.assertRaises(Exception):
				check(key, secret)
			self.assertEqual(frappe.session.user, "Guest")
