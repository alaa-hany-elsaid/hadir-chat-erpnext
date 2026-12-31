"""Bench test: a heartbeat Hadir answers 404 unknown_pairing (connected again to another site, or removed in
Hadir) forgets the pairing and says so; any other 404 keeps it (Session 2, 2026-12-30)."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from hadir_erpnext import pairing
from hadir_erpnext.hadir_client import HadirError


class TestHadirPairingLost(FrappeTestCase):
	def setUp(self):
		s = frappe.get_single("Hadir Settings")
		self.before = {k: s.get(k) for k in ("paired", "pairing_id", "lost_reason", "engine_url")}
		frappe.db.set_single_value(
			"Hadir Settings",
			{
				"paired": 1,
				"pairing_id": "test-pairing",
				"lost_reason": None,
				"engine_url": s.engine_url or "https://engine.test",
			},
		)

	def tearDown(self):
		frappe.db.set_single_value("Hadir Settings", self.before)

	def _heartbeat_refused(self, status, code):
		class Refusing:
			def request(self, *a, **k):
				raise HadirError(status, code, code)

		with (
			patch.object(pairing, "client", lambda: Refusing()),
			patch.object(pairing, "_forget_pairing", self._forget),
			patch.object(pairing, "is_paired", lambda: True),
			patch.object(pairing, "retry_contacts", lambda: None),
		):
			pairing.heartbeat()

	def _forget(self):
		frappe.db.set_single_value("Hadir Settings", {"paired": 0, "pairing_id": None})

	def test_unknown_pairing_forgets_and_says_why(self):
		self._heartbeat_refused(404, "unknown_pairing")
		s = frappe.get_single("Hadir Settings")
		self.assertFalse(s.paired)
		self.assertEqual(s.lost_reason, "unknown_pairing")

	def test_another_404_keeps_the_pairing(self):
		self._heartbeat_refused(404, "not_found")
		s = frappe.get_single("Hadir Settings")
		self.assertTrue(s.paired)
		self.assertFalse(s.lost_reason)
