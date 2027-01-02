"""«مساعد حاضر» writing (owner, 2027-01-02): erp_write also covers quotations, leads and submitting / cancelling sales
orders, and every change through Hadir says who made it. Made-up data only."""

import frappe
from frappe.tests.utils import FrappeTestCase

from hadir_erpnext import mcp, pairing

NOTE = "Done from Hadir by Sara (made up)"


class TestStaffWrites(FrappeTestCase):
	def test_the_write_right_covers_every_write_tool(self):
		perms = pairing.AUTOMATION_FEATURE_PERMS["erp_write"]
		self.assertEqual(set(perms["Sales Order"]), {"write", "submit", "cancel"})
		self.assertIn("create", perms["Quotation"])
		self.assertIn("create", perms["Lead"])

	def test_every_write_tool_says_who_did_it(self):
		writes = [name for name, (_fn, kind, _d, schema) in mcp.TOOLS.items() if kind == "write"]
		self.assertTrue(writes)
		for name in writes:
			self.assertIn("note", mcp.TOOLS[name][3]["properties"], name)
		lead = mcp.create_lead({"lead_name": "Staff Write Lead (made up)", "note": NOTE})
		comments = frappe.get_all(
			"Comment", filters={"reference_doctype": "Lead", "reference_name": lead["name"]}, pluck="content"
		)
		self.assertTrue(any(NOTE in (c or "") for c in comments))
		mcp.add_comment({"doctype": "Lead", "name": lead["name"], "content": "Call back", "note": NOTE})
		comments = frappe.get_all(
			"Comment", filters={"reference_doctype": "Lead", "reference_name": lead["name"]}, pluck="content"
		)
		self.assertTrue(any("Call back" in (c or "") and NOTE in (c or "") for c in comments))
		frappe.delete_doc("Lead", lead["name"], force=True, ignore_permissions=True)
