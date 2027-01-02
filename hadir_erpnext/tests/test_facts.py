"""What «حاضر AI» learns from ERPNext by itself: the company record (once per change) and the Web Pages every visitor
can open (any other page: its id with deleted, never its text), in batches of 50; nothing is marked sent while Hadir's side is not live (404)."""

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

	def _page(self, route, **extra):
		return frappe.get_doc(
			dict(
				{
					"doctype": "Web Page",
					"title": f"صفحة {route}",
					"route": route,
					"published": 1,
					"content_type": "Rich Text",
					"main_section": f"<p>نص {route} السري</p>",
				},
				**extra,
			)
		).insert(ignore_permissions=True)

	@staticmethod
	def _rows(client):
		return {
			row["external_id"]: row
			for _m, path, body in client.calls
			if path.endswith("/knowledge/pages")
			for row in body["pages"]
		}

	def _paired(self, client):
		return (
			patch.object(pairing, "is_paired", lambda: True),
			patch.object(pairing, "client", lambda: client),
		)

	def test_only_pages_every_visitor_can_open_are_learned(self):
		from frappe.utils import add_days, get_datetime_str, now_datetime

		public = self._page("hadir-public-test")
		draft = self._page("hadir-draft-test", published=0)
		later = self._page("hadir-later-test", start_date=get_datetime_str(add_days(now_datetime(), 3)))
		ended = self._page("hadir-ended-test")
		# Frappe clears a past end date on save: the date passes later, as it would in a shop.
		frappe.db.set_value(
			"Web Page", ended.name, "end_date", get_datetime_str(add_days(now_datetime(), -1))
		)
		client = _Client()
		first, second = self._paired(client)
		with first, second:
			self.assertGreaterEqual(facts.push_pages(), 1)
		rows = self._rows(client)
		learned = rows[f"Web Page:{public.name}"]
		self.assertFalse(learned["deleted"])
		self.assertIn("نص hadir-public-test السري", learned["body_text"])
		for page in (draft, later, ended):
			row = rows[f"Web Page:{page.name}"]
			self.assertTrue(row["deleted"], page.route)
			self.assertEqual(row["body_text"], "", page.route)
			self.assertEqual(row["title"], "", page.route)
		self.assertTrue(all(len(body["pages"]) <= 50 for _m, _p, body in client.calls))
		for page in (public, draft, later, ended):
			page.delete(ignore_permissions=True)

	def test_a_page_that_stops_being_public_or_is_deleted_is_told_at_once(self):
		page = self._page("hadir-change-test")
		client = _Client()
		first, second = self._paired(client)
		with first, second:
			page.main_section = "<p>النص الجديد من المحرر</p>"
			page.save(ignore_permissions=True)
			self.assertIn("النص الجديد من المحرر", self._rows(client)[f"Web Page:{page.name}"]["body_text"])
			page.published = 0
			page.save(ignore_permissions=True)
			row = self._rows(client)[f"Web Page:{page.name}"]
			self.assertTrue(row["deleted"])
			self.assertEqual(row["body_text"], "")
			name = page.name
			page.delete(ignore_permissions=True)
		last = [
			row
			for _m, _p, body in client.calls
			for row in body["pages"]
			if row["external_id"] == f"Web Page:{name}"
		][-1]
		self.assertTrue(last["deleted"])
		self.assertEqual(last["body_text"], "")

	def test_the_first_scan_sends_every_page_not_only_the_first_step(self):
		"""Owner, 2027-01-02: the first scan goes on until every page is sent (it stopped at 500)."""
		made = [self._page(f"hadir-scan-test-{n}") for n in range(5)]
		frappe.db.set_default("hadir_erpnext_pages_pushed_at", "")
		client = _Client()
		first, second = self._paired(client)
		with first, second, patch.object(facts, "PAGES_PER_STEP", 2):
			self.assertGreaterEqual(facts.push_pages(), 5)
		rows = self._rows(client)
		for page in made:
			self.assertIn(f"Web Page:{page.name}", rows)
			self.assertFalse(rows[f"Web Page:{page.name}"]["deleted"])
