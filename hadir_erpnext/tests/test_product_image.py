"""product_image (agreed with Session 4, 2026-12-31): Hadir's own users only; enabled sales items only; resized to at
most `size`; the image only."""

import base64
import io

import frappe
from frappe.tests.utils import FrappeTestCase
from PIL import Image

from hadir_erpnext import api, pairing


class TestProductImage(FrappeTestCase):
	def setUp(self):
		self.ai = pairing.ai_user_name()
		if not frappe.db.exists("User", self.ai):
			frappe.get_doc(
				{"doctype": "User", "email": self.ai, "first_name": "حاضر AI", "send_welcome_email": 0}
			).insert(ignore_permissions=True)

	def _item(self, code, **kw):
		if frappe.db.exists("Item", code):
			frappe.delete_doc("Item", code, force=True)
		# A fresh CI site has no units or item groups yet: the test makes its own.
		if not frappe.db.exists("UOM", "HTE Unit"):
			frappe.get_doc({"doctype": "UOM", "uom_name": "HTE Unit"}).insert(ignore_permissions=True)
		group = frappe.db.get_value("Item Group", {"is_group": 0}, "name")
		if not group:
			parent = frappe.db.get_value("Item Group", {"is_group": 1}, "name")
			group = (
				frappe.get_doc(
					{
						"doctype": "Item Group",
						"item_group_name": "HTE Group",
						"parent_item_group": parent,
						"is_group": 0,
					}
				)
				.insert(ignore_permissions=True)
				.name
			)
		return frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_name": code,
				"item_group": group,
				"stock_uom": "HTE Unit",
				**kw,
			}
		).insert(ignore_permissions=True)

	def test_answers(self):
		buf = io.BytesIO()
		Image.new("RGB", (900, 600), (10, 120, 200)).save(buf, format="PNG")
		f = frappe.get_doc(
			{"doctype": "File", "file_name": "hte-test.png", "content": buf.getvalue(), "is_private": 0}
		).insert(ignore_permissions=True)
		with_image = self._item("HTE-IMG-1", image=f.file_url)
		no_image = self._item("HTE-IMG-2")
		not_sold = self._item("HTE-IMG-3", is_sales_item=0, image=f.file_url)
		frappe.set_user(self.ai)
		try:
			answer = api.product_image(with_image.name, size=256)
			self.assertEqual(set(answer), {"mimetype", "data", "write_date"})
			self.assertLessEqual(max(Image.open(io.BytesIO(base64.b64decode(answer["data"]))).size), 256)
			self.assertEqual(api.product_image(no_image.name), {"error": "no_image"})
			self.assertEqual(api.product_image(not_sold.name), {"error": "not_for_sale"})
			self.assertEqual(api.product_image("HTE-NO-SUCH-ITEM"), {"error": "not_found"})
		finally:
			frappe.set_user("Administrator")
		with self.assertRaises(frappe.PermissionError):
			api.product_image(with_image.name)
