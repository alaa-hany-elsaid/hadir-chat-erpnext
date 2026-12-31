"""Bench test: the staff MCP accepts an employee's own key pair whichever way this Frappe keeps the secret
(a hash on 15.133+ and 16, encrypted before), and refuses a wrong secret."""

import frappe
from frappe.core.doctype.user.user import generate_keys
from frappe.tests.utils import FrappeTestCase

from hadir_erpnext.mcp import secret_matches


class TestMcpSecret(FrappeTestCase):
	def test_an_employee_key_pair_is_accepted_and_a_wrong_secret_refused(self):
		email = "hadir-test-mcp@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "Mcp",
					"send_welcome_email": 0,
					"roles": [{"role": "Sales User"}],
				}
			).insert(ignore_permissions=True)
		secret = generate_keys(email)["api_secret"]
		self.assertTrue(secret_matches(email, secret))
		self.assertFalse(secret_matches(email, secret + "x"))
		self.assertFalse(secret_matches(email, ""))
