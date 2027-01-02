"""customers_page (owner, 2027-01-02): every enabled, non-internal Customer, a page at a time; never a Supplier;
Hadir's read-only user only. Made-up data only."""

import frappe
from frappe.tests.utils import FrappeTestCase

from hadir_erpnext import customers
from hadir_erpnext.pairing import AI_ROLE


class TestCustomersPage(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("Role", AI_ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": AI_ROLE, "desk_access": 1}).insert(
				ignore_permissions=True
			)
		self.made = []
		for name, extra in (
			("عميل تجريبي S1 (made up)", {"customer_type": "Individual", "mobile_no": "+966500000902"}),
			("شركة تجريبية S1 (made up)", {"customer_type": "Company"}),
			("عميل معطل S1 (made up)", {"customer_type": "Individual", "disabled": 1}),
		):
			doc = frappe.get_doc(dict({"doctype": "Customer", "customer_name": name}, **extra)).insert(
				ignore_permissions=True
			)
			self.made.append(doc)
		self.since = str(min(d.modified for d in self.made)).replace(" ", "T")
		email = "hadir-customers-reader@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "Reader",
					"send_welcome_email": 0,
					"roles": [{"role": AI_ROLE}],
				}
			).insert(ignore_permissions=True)
		self.reader = email

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def test_customers_only_in_pages_that_never_skip_or_repeat(self):
		frappe.set_user(self.reader)
		seen, cursor, pages = [], None, 0
		while True:
			answer = customers.customers_page(cursor=cursor, limit=1, updated_since=self.since)
			seen += answer["customers"]
			pages += 1
			self.assertLess(pages, 500, "the pages end")
			cursor = answer["next_cursor"]
			if not cursor:
				break
		ids = [row["id"] for row in seen]
		self.assertEqual(len(ids), len(set(ids)))
		self.assertGreaterEqual(pages, 2)
		person, company, disabled = self.made
		self.assertIn(person.name, ids)
		self.assertIn(company.name, ids)
		self.assertNotIn(disabled.name, ids)
		row = next(r for r in seen if r["id"] == person.name)
		self.assertEqual(row["mobile"], "+966500000902")
		self.assertIsNone(row["company_name"])
		self.assertTrue(row["updated_at"].endswith("Z"))
		self.assertEqual(
			next(r for r in seen if r["id"] == company.name)["company_name"], company.customer_name
		)

	def test_only_hadir_may_ask(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			customers.customers_page()
