"""Signed-in website customers (contract v6, owner 2027-01-02): a website user linked to a Customer is sent as
«erpnext:<Customer>», signed on the server; the page data is never cached. Made-up data only."""

import hashlib
import hmac
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from hadir_erpnext import pairing

SECRET = "identity-secret-test"
CONFIG = {
	"base_url": "https://app.hadir.chat",
	"sdk_path": "/packs/js/sdk.js",
	"plan": {"widget": True},
	"widget": {"website_token": "web-token-test"},
}
SETTINGS = frappe._dict(
	paired=1, widget_enabled=1, widget_include="", widget_exclude="", widget_inbox=7, widget_hide_on_phones=0
)


class TestHadirIdentity(FrappeTestCase):
	def setUp(self):
		for name, value in (("settings", lambda: SETTINGS), ("website_config", lambda _inbox=None: CONFIG)):
			p = patch.object(pairing, name, value)
			p.start()
			self.addCleanup(p.stop)
		frappe.cache().set_value("hadir_widget_identity_secret", SECRET)
		self.addCleanup(lambda: frappe.cache().delete_value("hadir_widget_identity_secret"))
		email = "buyer-hadir-test@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": "Buyer", "user_type": "Website User"}
			).insert(ignore_permissions=True)
		self.user = email

	def test_a_user_linked_to_a_customer_is_that_store_customer(self):
		customer = "Hadir Test Customer (made up)"
		with patch.object(pairing, "website_customer", lambda _user: customer):
			page = pairing.widget_page_data("/shop", "en", self.user)
		identifier = pairing.store_identifier(customer, self.user)
		self.assertEqual(page["user"]["identifier"], identifier)
		self.assertEqual(
			page["user"]["identifier_hash"],
			hmac.new(SECRET.encode(), identifier.encode(), hashlib.sha256).hexdigest(),
		)
		self.assertNotIn("phone_number", page["user"])
		self.assertNotIn(SECRET, str(page))

	def test_a_user_who_is_no_customer_keeps_todays_identity_and_a_visitor_gets_none(self):
		with patch.object(pairing, "website_customer", lambda _user: None):
			page = pairing.widget_page_data("/shop", "en", self.user)
		self.assertFalse(page["user"]["identifier"].startswith("erpnext:"))
		self.assertNotIn("user", pairing.widget_page_data("/shop", "en", "Guest"))

	def test_the_customer_is_found_through_the_users_contact(self):
		self.assertIsNone(pairing.website_customer("Guest"))
		self.assertIsNone(pairing.website_customer(self.user), "a user with no contact is no customer")

	def test_the_identifier_names_the_site_the_customer_and_the_person(self):
		from urllib.parse import quote

		frappe.db.set_default(pairing.LINKED_SITE_KEY, "https://Shop.Example.com:8443/app")
		self.addCleanup(lambda: frappe.db.set_default(pairing.LINKED_SITE_KEY, ""))
		# The customer opened the page on another host name: the identifier still carries the site Hadir was linked with.
		with patch.object(frappe.utils, "get_url", lambda *a, **k: "https://other-host.example.net/shop"):
			one = pairing.store_identifier("Rayhan: Co", "sara@example.com")
			two = pairing.store_identifier("Rayhan: Co", "omar@example.com")
		self.assertEqual(
			one, "erpnext:shop.example.com:" + quote("Rayhan: Co", safe="") + ":sara%40example.com"
		)
		self.assertNotEqual(one, two, "two people of one customer are two identities")
