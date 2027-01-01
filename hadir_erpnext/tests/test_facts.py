"""What «حاضر AI» learns from ERPNext by itself: the company record (once per change) and the Web Pages, in batches of
50; nothing is marked sent while Hadir's side is not live (404)."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from hadir_erpnext import facts, pairing


class _Client:
	def __init__(self, fail=False):
		self.calls, self.fail = [], fail

	def request(self, method, path, body=None, **_kw):
		if self.fail:
			raise RuntimeError("404")
		self.calls.append((method, path, body))
		return {}


class TestHadirFacts(FrappeTestCase):
	def setUp(self):
		frappe.db.set_default("hadir_erpnext_company_digest", "")
		frappe.db.set_default("hadir_erpnext_pages_pushed_at", "")
		# A bare test site may have no company yet: the default one is stubbed.
		self._company = patch.object(
			pairing, "_default_company", lambda: {"name": "Hadir Test Co", "currency": "SAR"}
		)
		self._company.start()
		self.addCleanup(self._company.stop)

	def test_company_facts_once_per_change(self):
		client = _Client()
		with (
			patch.object(pairing, "is_paired", lambda: True),
			patch.object(pairing, "client", lambda: client),
		):
			self.assertTrue(facts.push_company())
			self.assertFalse(facts.push_company())
		sent = [body for _m, path, body in client.calls if path == "/api/v1/hadir/erpnext/company"]
		self.assertEqual(len(sent), 1)
		self.assertTrue(sent[0]["name"])
		self.assertIn("time_zone", sent[0])

	def test_nothing_marked_sent_while_hadir_is_not_ready(self):
		with (
			patch.object(pairing, "is_paired", lambda: True),
			patch.object(pairing, "client", lambda: _Client(fail=True)),
		):
			self.assertFalse(facts.push_company())
		client = _Client()
		with (
			patch.object(pairing, "is_paired", lambda: True),
			patch.object(pairing, "client", lambda: client),
		):
			self.assertTrue(facts.push_company())

	def test_web_pages_in_batches_with_unpublished_as_deleted(self):
		page = frappe.get_doc(
			{
				"doctype": "Web Page",
				"title": "الأسئلة الشائعة هادر",
				"route": "hadir-faq-test",
				"published": 0,
				"content_type": "Rich Text",
				"main_section": "<p>الشحن خلال يومين</p>",
			}
		).insert(ignore_permissions=True)
		client = _Client()
		with (
			patch.object(pairing, "is_paired", lambda: True),
			patch.object(pairing, "client", lambda: client),
		):
			self.assertGreaterEqual(facts.push_pages(), 1)
		rows = [
			row
			for _m, path, body in client.calls
			if path.endswith("/knowledge/pages")
			for row in body["pages"]
		]
		mine = next(row for row in rows if row["external_id"] == f"Web Page:{page.name}")
		self.assertIn("الشحن خلال يومين", mine["body_text"])
		self.assertTrue(mine["deleted"])
		self.assertTrue(all(len(body["pages"]) <= 50 for _m, _p, body in client.calls))
		page.delete(ignore_permissions=True)
