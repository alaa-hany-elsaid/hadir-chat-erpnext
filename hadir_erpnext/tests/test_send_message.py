"""«أرسل رسالة» (0.4.0, contract v5): the channel list from Hadir, «تلقائي» first, a template only when needed, the real
reason of a refusal. Hadir's API is a stand-in; made-up data only."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from hadir_erpnext import api, pairing
from hadir_erpnext.hadir_client import HadirError

CHANNELS = {
	"partner": {"display_name": "Test Lead", "phone_masked": "+9665•••0001", "email_masked": None},
	"recommended": {"inbox_id": 41, "key": "whatsapp", "needs_template": True},
	"channels": [
		{
			"inbox_id": 41,
			"key": "whatsapp",
			"name": "WA Sales",
			"state": "needs_template",
			"reason": "whatsapp_window_closed",
			"reason_text": {"ar": "اختر قالباً", "en": "Choose a template"},
			"needs_template": True,
		},
		{
			"inbox_id": 42,
			"key": "email",
			"name": "Mail",
			"state": "ok",
			"reason": "email_ok",
			"reason_text": None,
			"needs_template": False,
		},
		{
			"inbox_id": 43,
			"key": "messenger",
			"name": "FB",
			"state": "disabled",
			"reason": "messenger_window_closed",
			"reason_text": {"ar": "ماسنجر مغلق", "en": "Messenger closed"},
			"needs_template": False,
		},
		{
			"inbox_id": 44,
			"key": "sms",
			"name": "SMS",
			"state": "ok",
			"reason": "sms_ok",
			"reason_text": None,
			"needs_template": False,
			"costs_merchant": True,
		},
	],
}


class _Client:
	def __init__(self, refuse=None):
		self.calls, self.refuse = [], refuse

	def request(self, method, path, body=None, **_kw):
		self.calls.append((method, path, body))
		if "/channels?" in path:
			return CHANNELS
		if "/templates?" in path:
			return {"templates": [{"id": 9, "name": "order_ready", "language": "ar"}]}
		if path.endswith("/messages") and self.refuse:
			raise self.refuse
		return {"message_id": 1, "conversation_id": 2, "status": "sent", "channel": "email"}


class TestSendMessage(FrappeTestCase):
	def setUp(self):
		self.lead = frappe.get_doc({"doctype": "Lead", "lead_name": "Hadir Test Lead (made up)"}).insert(
			ignore_permissions=True
		)
		self.addCleanup(
			lambda: frappe.delete_doc("Lead", self.lead.name, force=True, ignore_permissions=True)
		)

	def _with(self, client):
		return (
			patch.object(pairing, "is_paired", lambda: True),
			patch.object(pairing, "client", lambda: client),
		)

	def test_the_list_starts_with_automatic_and_shows_why_a_channel_cannot_send(self):
		client = _Client()
		first, second = self._with(client)
		with first, second:
			info = api.send_channels("Lead", self.lead.name)
		self.assertEqual([r["key"] for r in info["rows"]], ["auto", "whatsapp", "email", "messenger", "sms"])
		self.assertTrue(info["rows"][0]["needs_template"])
		messenger = next(r for r in info["rows"] if r["key"] == "messenger")
		self.assertEqual(messenger["state"], "disabled")
		self.assertIn(messenger["reason_text"], ("ماسنجر مغلق", "Messenger closed"))
		email = next(r for r in info["rows"] if r["key"] == "email")
		self.assertTrue(email["reason_text"], "a reason without Hadir words is worded by the app")
		self.assertEqual(list(info["templates"]), ["41"])
		self.assertFalse(info["can_attach"], "a lead has no PDF")
		self.assertTrue(all(m == "GET" for m, _p, _b in client.calls))

	def test_automatic_and_a_chosen_email_channel(self):
		client = _Client()
		first, second = self._with(client)
		with first, second:
			api.send_through_pairing("Lead", self.lead.name, channel="auto", template_id="9", values="S1\nS2")
			api.send_through_pairing("Lead", self.lead.name, channel="42", content="Hello", subject="Offer")
		auto, email = [b for m, _p, b in client.calls if m == "POST"]
		self.assertEqual(auto["channel"], "auto")
		self.assertNotIn("inbox_id", auto)
		self.assertEqual((auto["template_id"], auto["params"]), ("9", ["S1", "S2"]))
		self.assertEqual(email["inbox_id"], 42)
		self.assertNotIn("channel", email)
		self.assertNotIn("template_id", email)
		self.assertEqual((email["content"], email["subject"]), ("Hello", "Offer"))

	def test_a_refusal_shows_the_real_reason(self):
		cases = [
			(
				HadirError(409, "channel_unavailable", "x", body={"reason": "no_email"}),
				("email address", "بريد"),
			),
			(
				HadirError(
					422,
					"no_channel",
					"x",
					body={"reasons": [{"key": "messenger", "reason": "messenger_window_closed"}]},
				),
				("Messenger", "ماسنجر"),
			),
			(
				HadirError(
					422, "no_payment_route", "x", body={"reason_text": {"ar": "سبب", "en": "English reason"}}
				),
				("سبب", "English reason"),
			),
		]
		for error, words in cases:
			first, second = self._with(_Client(refuse=error))
			with first, second, self.assertRaises(frappe.ValidationError) as caught:
				api.send_through_pairing("Lead", self.lead.name, channel="42", content="Hello")
			self.assertTrue(any(w in str(caught.exception) for w in words), str(caught.exception))
