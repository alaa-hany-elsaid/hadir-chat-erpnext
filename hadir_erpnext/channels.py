"""«أرسل رسالة» (0.4.0, contract v5): the words for why a channel can or cannot send, shared by the send dialog, the
conversation reply box and the payment link. Hadir sends each row's reason in Arabic and English; a reason that comes
back only as a key (an error) is worded here, in the same words."""

import frappe
from frappe import _

REASONS = {
	"open_window": "The conversation is open: you can write a normal message",
	"human_agent_window": "Open for a staff reply up to 7 days after the customer's last message",
	"email_ok": "Goes by email",
	"sms_ok": "Goes by SMS (charged to your account)",
	"whatsapp_window_closed": "Over 24 hours since the customer's last message: choose an approved template",
	"messenger_window_closed": "Over 24 hours since the customer's last Messenger message: you can send once they write again",
	"instagram_window_closed": "Over 24 hours since the customer's last Instagram message: you can send once they write again",
	"telegram_not_started": "The customer has not started a Telegram chat with you",
	"not_on_channel": "The customer has never written to you on this channel",
	"no_phone": "The record has no valid mobile number for this customer",
	"no_email": "The record has no email address for this customer",
	"opted_out": "The customer asked to stop messages on this channel",
	"blocked": "The customer is blocked in Hadir",
	"no_template": "This number has no approved WhatsApp template",
	"channel_disconnected": "The channel is not connected: reconnect it in Hadir",
	"sms_not_configured": "SMS is not set up in Hadir",
	"plan_locked": "Not available on your current plan",
	"no_open_conversation_many_numbers": "The customer has no open conversation and the workspace has several WhatsApp numbers: open a conversation with the customer first",
	"no_whatsapp_number": "The workspace has no WhatsApp number connected",
}


def pick_text(given):
	"""Hadir's own {ar, en} sentence in the user's language, else None."""
	if not isinstance(given, dict):
		return None
	lang = "ar" if (frappe.local.lang or "").startswith("ar") else "en"
	return given.get(lang) or given.get("en") or given.get("ar")


def reason_text(key, given=None):
	"""The sentence for a reason key: Hadir's own words when it sent them, else ours, else the key itself."""
	text = pick_text(given)
	if text:
		return text
	return _(REASONS[key]) if key in REASONS else (key or "")
