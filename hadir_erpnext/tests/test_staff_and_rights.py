"""Owner, 2026-12-31: a staff action's idempotency key is reserved before it runs; a right not listed yet right after
pairing is fetched once."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from hadir_erpnext import api, mcp, pairing


class TestStaffAndRights(FrappeTestCase):
	def test_an_idempotency_key_is_reserved_before_the_tool_runs(self):
		key = f"hadir_tool:test:{frappe.generate_hash(length=8)}"
		self.assertIsNone(mcp._reserve(key))
		# The same key while the first is still running: in progress, never a second run.
		self.assertEqual(mcp._reserve(key), '{"error": "in_progress"}')
		frappe.cache().set(frappe.cache().make_key(key), b'{"payment_entry": "ACC-PAY-1"}', ex=60)
		self.assertEqual(mcp._reserve(key), '{"payment_entry": "ACC-PAY-1"}')
		# A refused action gives the key back: the same key may run again.
		mcp._release(key)
		self.assertIsNone(mcp._reserve(key))
		mcp._release(key)

	def test_a_right_not_listed_yet_is_fetched_once(self):
		frappe.cache().delete_value("hadir_rights_refreshed_at")
		calls = []

		def heartbeat(members=True):
			calls.append(members)

		with (
			patch.object(pairing, "is_bot", lambda user: True),
			patch.object(pairing, "engine_setting", side_effect=[[], ["payment_record"]]),
			patch.object(pairing, "heartbeat", heartbeat),
		):
			api._bot_with("payment_record")
		self.assertEqual(calls, [False])
		# Within the minute, no second call to Hadir: refused as before.
		with (
			patch.object(pairing, "is_bot", lambda user: True),
			patch.object(pairing, "engine_setting", lambda key, default=None: []),
			patch.object(pairing, "heartbeat", heartbeat),
			self.assertRaises(frappe.PermissionError),
		):
			api._bot_with("payment_record")
		self.assertEqual(calls, [False])
