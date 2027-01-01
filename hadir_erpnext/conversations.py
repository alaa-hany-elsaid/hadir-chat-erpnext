"""«Hadir conversations» inside ERPNext (owner item 6, contract §5 with v4.1): the customer's Hadir Chat conversations on
the Customer, Sales Order and Sales Invoice, both directions, and a reply from here. Every call passes the ERPNext user;
Hadir decides what they may see and as whom a reply is sent."""

import secrets

import frappe
from frappe import _

from . import pairing
from .channels import pick_text, reason_text
from .hadir_client import HadirError

DOCTYPES = ("Customer", "Sales Order", "Sales Invoice", "Quotation")


def _customer(doctype, name):
	if doctype not in DOCTYPES:
		frappe.throw(_("Not available here."))
	frappe.has_permission(doctype, "read", doc=name, throw=True)
	if doctype == "Customer":
		return name
	field = "party_name" if doctype == "Quotation" else "customer"
	return frappe.db.get_value(doctype, name, field)


def _call(method, path, body=None):
	if frappe.db.get_value("User", frappe.session.user, "hadir_link_state") == "blocked":
		frappe.throw(_("Stopped: ask a Hadir Chat administrator."))
	if not pairing.is_paired():
		frappe.throw(_("This site is not connected to Hadir Chat yet."))
	try:
		return (
			pairing.client().request(method, path, body)
			if body is not None
			else pairing.client().request(method, path)
		)
	except HadirError as e:
		given = pick_text(e.field("reason_text"))
		if given:
			frappe.throw(given)
		if e.code == "channel_unavailable":
			# Contract v5.4: the channel's real reason (Messenger / Instagram window, not connected, ...).
			frappe.throw(_("This channel cannot send now: {0}").format(reason_text(e.field("reason"))))
		if e.status == 409 or e.code in ("window_closed", "needs_template"):
			frappe.throw(
				_(
					"The customer has not written in the last 24 hours: send a WhatsApp template («Send message»)."
				)
			)
		if e.status == 429:
			frappe.throw(_("Too many requests to Hadir Chat. Wait a minute and try again."))
		if e.code == "unknown_user":
			frappe.throw(
				_(
					"Hadir Chat does not know your user yet: ask an administrator to press «Send my team again»."
				)
			)
		if e.code == "blocked":
			frappe.throw(_("Stopped: ask a Hadir Chat administrator."))
		if e.status == 403:
			frappe.throw(_("Hadir Chat does not allow this for your account."))
		frappe.throw(_("Hadir Chat did not answer ({0}).").format(e.code or e.status))


def _user():
	return frappe.utils.quote(frappe.session.user, safe="")


@frappe.whitelist(methods=["GET"])
def threads(doctype: str, name: str):
	customer = _customer(doctype, name)
	if not customer:
		return []
	answer = _call(
		"GET", f"/api/v1/hadir/erpnext/threads?partner={frappe.utils.quote(customer, safe='')}&user={_user()}"
	)
	return answer.get("threads") or []


@frappe.whitelist(methods=["GET"])
def messages(doctype: str, name: str, conversation_id: int):
	_customer(doctype, name)
	answer = _call("GET", f"/api/v1/hadir/erpnext/threads/{int(conversation_id)}/messages?user={_user()}")
	return {"messages": answer.get("messages") or [], "more": bool(answer.get("more"))}


@frappe.whitelist(methods=["POST"])
def reply(doctype: str, name: str, conversation_id: int, content: str, private: int = 0):
	_customer(doctype, name)
	content = (content or "").strip()
	if not content:
		frappe.throw(_("Write the reply first."))
	return _call(
		"POST",
		f"/api/v1/hadir/erpnext/threads/{int(conversation_id)}/reply",
		{
			"user": frappe.session.user,
			"content": content[:4000],
			"private": bool(int(private or 0)),
			"idempotency_key": secrets.token_hex(16),
		},
	)
