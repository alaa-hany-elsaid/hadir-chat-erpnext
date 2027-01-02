import json
import urllib.parse

import frappe
from frappe import _

from .channels import pick_text, reason_text
from .hadir_client import HadirClient, HadirError


def _settings():
	return frappe.get_single("Hadir Settings")


def _client():
	from .pairing import api_base

	s = _settings()
	return HadirClient(
		s.get_password("api_key", raise_exception=False),
		s.get_password("signing_secret", raise_exception=False),
		api_base(),
	)


def _customer_for(doctype, name):
	if doctype == "Customer":
		return frappe.get_doc("Customer", name)
	doc = frappe.get_doc(doctype, name)
	customer = (
		doc.get("customer")
		or doc.get("party_name")
		or (doc.get("party") if doc.get("party_type") == "Customer" else None)
	)
	return (
		frappe.get_doc("Customer", customer) if customer and frappe.db.exists("Customer", customer) else None
	)


@frappe.whitelist()
def default_phone(doctype: str, name: str) -> str:
	frappe.has_permission(doctype, "read", doc=name, throw=True)
	customer = _customer_for(doctype, name)
	return (customer and (customer.get("mobile_no") or customer.get("phone"))) or ""


@frappe.whitelist(methods=["POST"])
def send_message(
	doctype: str,
	name: str,
	phone: str | None = None,
	text: str | None = None,
	template_name: str | None = None,
	template_language: str = "ar",
	template_params: str = "{}",
):
	"""«إرسال واتساب» through Hadir Chat: POST only (CSRF checked), the «Hadir Send WhatsApp»
	role, read access to the record, and always the customer's own number (`phone` is ignored)."""
	frappe.only_for(["Hadir Send WhatsApp", "System Manager"])
	frappe.has_permission(doctype, "read", doc=name, throw=True)
	phone = default_phone(doctype, name)
	if not phone:
		frappe.throw(_("This customer has no phone number."))
	s = _settings()
	if not s.inbox_id:
		frappe.throw(_("Choose the WhatsApp inbox in Hadir Settings first."))
	template = None
	if template_name:
		try:
			params = json.loads(template_params or "{}")
		except ValueError:
			frappe.throw(_("Template parameters must be JSON."))
		template = {"name": template_name, "language": template_language or "ar", "processed_params": params}
	try:
		_client().send_message(
			inbox_id=int(s.inbox_id), to=phone, text=None if template else text, template=template
		)
	except HadirError as e:
		frappe.throw(_("Hadir Chat did not send it: {0}").format(str(e)))
	frappe.get_doc(doctype, name).add_comment(
		"Info", _("WhatsApp sent through Hadir Chat to {0}.").format(phone)
	)
	return {"ok": True}


# ---------------------------------------------------------------- pairing
from . import pairing
from .hadir_client import verify

_SEEN = {}


# POST only (Frappe checks the CSRF token on POST), System Manager inside, no address argument.
@frappe.whitelist(methods=["POST"])
def pair(code: str):
	return pairing.do_pair(code)


@frappe.whitelist(methods=["POST"])
def unpair():
	pairing.do_unpair()
	return {"ok": True}


@frappe.whitelist(methods=["POST"])
def link_every_employee():
	frappe.only_for("System Manager")
	frappe.enqueue("hadir_erpnext.pairing.push_members_job", queue="short", enqueue_after_commit=True)
	return {"ok": True, "queued": True}


def _signed_by_hadir():
	"""True when the request is signed with this site's pairing secret and is not a replay (±5 minutes)."""
	import time

	req = frappe.request
	s = pairing.settings()
	sig = req.headers.get("X-Hadir-Signature", "")
	path = req.path + (("?" + req.query_string.decode()) if req.query_string else "")
	ok = (
		bool(s.pairing_id)
		and req.headers.get("X-Hadir-Pairing") == s.pairing_id
		and verify(
			s.get_password("pairing_secret", raise_exception=False),
			req.headers.get("X-Hadir-Timestamp"),
			sig,
			"POST",
			path,
			req.get_data(as_text=True),
		)
		and sig not in _SEEN
	)
	if ok:
		_SEEN[sig] = time.time()
	return ok


# Guest by design: the engine calls these without a session. A request is refused (401) unless it is
# signed with this site's pairing secret and the signature is not a replay.
@frappe.whitelist(allow_guest=True, methods=["POST"])  # nosemgrep: guest-whitelisted-method
def sync_members():
	"""Engine → app: the app then pushes its employees."""
	if not _signed_by_hadir():
		frappe.local.response.http_status_code = 401
		return {"error_code": "signature_invalid"}
	# Only after the signature check; it only queues the employee push (System Manager work).
	frappe.set_user("Administrator")  # nosemgrep: frappe-setuser
	frappe.enqueue("hadir_erpnext.pairing.push_members", queue="short", first=True)
	frappe.local.response.http_status_code = 202
	return {"status": "queued"}


@frappe.whitelist(allow_guest=True, methods=["POST"])  # nosemgrep: guest-whitelisted-method
def settings_changed():
	"""Engine → app (contract v3 §7): an administrator saved the settings in Hadir; keep them at once."""
	import json

	if not _signed_by_hadir():
		frappe.local.response.http_status_code = 401
		return {"error_code": "signature_invalid"}
	try:
		body = json.loads(frappe.request.get_data(as_text=True) or "{}")
	except ValueError:
		frappe.local.response.http_status_code = 422
		return {"error_code": "invalid_body"}
	frappe.set_user("Administrator")  # nosemgrep: frappe-setuser
	pairing.store_engine_settings(body.get("settings"))
	pairing.apply_widget_recommended(body.get("settings"))
	if isinstance(body.get("rights"), list):
		pairing._store_rights(body["rights"])
	return {"status": "stored"}


@frappe.whitelist(methods=["POST"])
def invoice_share_link(name: str):
	"""A Document Share Key link to the invoice's print view, for «حاضر AI» to send the customer. POST only:
	it creates a share key (a GET must not change anything). The caller (the «حاضر AI» user or an
	employee's key) must be allowed to read the invoice."""
	from frappe.utils import add_days, get_url, nowdate

	frappe.has_permission("Sales Invoice", "read", doc=name, throw=True)
	doc = frappe.get_doc("Sales Invoice", name)
	live = frappe.get_all(
		"Document Share Key",
		filters={
			"reference_doctype": "Sales Invoice",
			"reference_docname": name,
			"expires_on": [">", nowdate()],
			"owner": ["in", pairing._share_key_owners()],
		},
		fields=["key", "expires_on"],
		order_by="expires_on desc",
		limit=1,
	)
	if live:
		key, expires = live[0].key, live[0].expires_on
	else:
		expires = add_days(nowdate(), 7)
		key = doc.get_document_share_key(expires_on=expires)
	url = get_url(
		f"/printview?doctype=Sales%20Invoice&name={frappe.utils.quote(name)}&key={key}&format=Standard"
	)
	return {"url": url, "expires_at": f"{expires}T23:59:59Z"}


def set_payment_method(doc, method=None):
	"""Sales Order before_save: hadir_payment_method = the order's payment terms template (its name, the id
	the merchant picks from in Hadir's «cod_payment_methods» setting). The app no longer guesses cash on
	delivery from a name: Hadir decides it from the merchant's choice and from whether the order was paid
	online (advance paid / a Payment Request), owner decision 2026-12-29. ERPNext 15 and 16 have no
	payment_gateway field on the Sales Order."""
	terms = doc.get("payment_terms_template") or ""
	if terms and doc.get("hadir_payment_method") != terms:
		doc.hadir_payment_method = terms


# ---------------------------------------------------------------- «إرسال واتساب» through the connection (contract R10)
DOC_DOCTYPES = ("Sales Invoice", "Sales Order", "Quotation", "Delivery Note", "POS Invoice")
SEND_DOCTYPES = (*DOC_DOCTYPES, "Customer", "Payment Entry", "Lead")


@frappe.whitelist(methods=["GET"])
def send_options():
	"""«Channel · message» and «Channel · template (language)» for the channels this user may send from."""
	frappe.only_for(["Hadir Send WhatsApp", "System Manager"])
	if not pairing.is_paired():
		return {"paired": False, "options": []}
	user = frappe.utils.quote(frappe.session.user, safe="")
	try:
		inboxes = (
			pairing.client().request("GET", f"/api/v1/hadir/erpnext/inboxes?user={user}").get("inboxes") or []
		)
		out = []
		for inbox in inboxes:
			label = inbox.get("name") or str(inbox.get("id"))
			out.append({"value": f"{inbox.get('id')}|", "label": _("{0} · message").format(label)})
			for t in (
				pairing.client()
				.request("GET", f"/api/v1/hadir/erpnext/templates?user={user}&inbox={inbox.get('id')}")
				.get("templates")
				or []
			):
				out.append(
					{
						"value": f"{inbox.get('id')}|{t.get('id')}",
						"label": f"{label} · {t.get('name')} ({t.get('language') or ''})",
					}
				)
		return {"paired": True, "options": out}
	except HadirError:
		return {"paired": True, "options": []}


@frappe.whitelist(methods=["GET"])
def send_recipient(doctype: str, name: str) -> dict:
	"""Who «WhatsApp» sends to, shown read-only in the dialog like in Odoo: the record's own contact and phone."""
	frappe.only_for(["Hadir Send WhatsApp", "System Manager"])
	if doctype not in SEND_DOCTYPES:
		frappe.throw(_("This document cannot be sent from ERPNext."))
	frappe.has_permission(doctype, "read", doc=name, throw=True)
	doc = frappe.get_doc(doctype, name)
	if doc.get("contact_person") and frappe.db.exists("Contact", doc.contact_person):
		contact = frappe.get_doc("Contact", doc.contact_person)
		phone, _email = pairing._customer_phone_email(contact)
		return {
			"name": contact.get("full_name") or contact.name,
			"phone": phone or doc.get("contact_mobile") or "",
		}
	customer = _customer_for(doctype, name) if doctype != "Lead" else doc
	if not customer:
		return {"name": "", "phone": ""}
	phone, _email = pairing._customer_phone_email(customer)
	return {
		"name": customer.get("customer_name") or customer.get("lead_name") or customer.name,
		"phone": phone or "",
	}


def _record_partner(doctype, name):
	"""The record's own contact (R10): its Contact when it names one, else its customer, else the lead itself."""
	doc = frappe.get_doc(doctype, name)
	if doctype == "Lead":
		return name
	if doc.get("contact_person"):
		return doc.contact_person
	customer = _customer_for(doctype, name)
	return customer.name if customer else None


AUTO = "auto"


@frappe.whitelist(methods=["GET"])
def send_channels(doctype: str, name: str) -> dict:
	"""«أرسل رسالة» (contract v5.1): the workspace's channels for this record's own contact, read-only on Hadir's side.
	«تلقائي» first when Hadir can pick one; each channel with its state and reason; templates only for the WhatsApp
	numbers that need one now."""
	frappe.only_for(["Hadir Send WhatsApp", "System Manager"])
	if doctype not in SEND_DOCTYPES:
		frappe.throw(_("This document cannot be sent from ERPNext."))
	frappe.has_permission(doctype, "read", doc=name, throw=True)
	if not pairing.is_paired():
		return {"paired": False}
	partner = _record_partner(doctype, name)
	if not partner:
		frappe.throw(_("This record has no customer."))
	query = {"partner": partner, "user": frappe.session.user}
	if doctype in DOC_DOCTYPES:
		query.update(document_model=doctype, document_id=name)
	client = pairing.client()
	try:
		answer = client.request("GET", "/api/v1/hadir/erpnext/channels?" + urllib.parse.urlencode(query))
	except HadirError as e:
		frappe.throw(_send_error(e))
	channels = answer.get("channels") or []
	recommended = answer.get("recommended") or None
	rows = []
	if recommended:
		now = next((r for r in channels if r.get("inbox_id") == recommended.get("inbox_id")), {})
		shown = now.get("name") or recommended.get("key") or ""
		rows.append(
			{
				"value": AUTO,
				"key": AUTO,
				"inbox_id": recommended.get("inbox_id"),
				"label": _("Automatic: the best channel (now: {0})").format(shown),
				"state": "needs_template" if recommended.get("needs_template") else "ok",
				"needs_template": bool(recommended.get("needs_template")),
				"reason_text": _("Now: {0}").format(shown),
			}
		)
	for row in channels:
		label = row.get("name") or row.get("key") or ""
		if row.get("costs_merchant"):
			label = _("{0} (charged to your account)").format(label)
		rows.append(
			{
				"value": str(row.get("inbox_id")),
				"key": row.get("key") or "",
				"inbox_id": row.get("inbox_id"),
				"label": label,
				"state": row.get("state")
				if row.get("state") in ("ok", "needs_template", "disabled")
				else "disabled",
				"needs_template": bool(row.get("needs_template")),
				"reason_text": reason_text(row.get("reason"), row.get("reason_text")),
			}
		)
	templates = {}
	for inbox in sorted({r["inbox_id"] for r in rows if r["needs_template"] and r.get("inbox_id")}):
		try:
			found = client.request(
				"GET",
				"/api/v1/hadir/erpnext/templates?"
				+ urllib.parse.urlencode({"user": frappe.session.user, "inbox": inbox}),
			).get("templates")
		except HadirError:
			found = []
		templates[str(inbox)] = [
			{"value": str(t.get("id")), "label": f"{t.get('name')} ({t.get('language') or ''})"}
			for t in found or []
		]
	person = answer.get("partner") or {}
	return {
		"paired": True,
		"recipient": {
			"name": person.get("display_name") or "",
			"phone": person.get("phone_masked") or "",
			"email": person.get("email_masked") or "",
		},
		"rows": rows,
		"templates": templates,
		# The PDF only goes to the document's own contact (Hadir checks it again: recipient_not_proven).
		"can_attach": doctype in DOC_DOCTYPES,
	}


SEND_ERRORS = {
	"system_changed": "This site is not the one connected to Hadir Chat. Connect it again with a new code from Hadir Chat.",
	"window_closed": "The customer has not written in the last 24 hours: choose a WhatsApp template.",
	"needs_template": "Over 24 hours since the customer's last message: choose an approved template",
	"template_needs_document_header": "This template cannot carry the PDF. Choose a template with a document, or send without the PDF.",
	"recipient_not_on_record": "This email address is not one of the customer's own addresses.",
	"recipient_not_proven": "The PDF goes only to the document's own customer: send it without the PDF, or from the customer's document.",
	"private": "This contact is private in Hadir Chat.",
	"invalid_phone": "The customer's phone number is not valid.",
	"partner_mismatch": "This customer does not belong to the document.",
	"no_document": "This record has no PDF to attach.",
	"not_customer_document": "Only a confirmed customer document can be sent from ERPNext.",
	"record_not_this_customer": "This document is not for this conversation's customer.",
	"unavailable": "ERPNext did not answer Hadir Chat in time; try again in a minute.",
	"system_refused": "ERPNext refused to let Hadir Chat read this document.",
	"template_not_found": "The template does not exist or is not approved.",
	"document_required": "This template needs the document: tick «Attach the document (PDF)».",
	"unknown_user": "Hadir Chat does not know your user yet: ask an administrator to press «Send my team again».",
	"not_found": "Hadir Chat cannot find this customer or document yet; try again in a minute.",
	"not_allowed": "Hadir Chat does not allow this for your account.",
	"blocked": "Stopped: ask a Hadir Chat administrator.",
}


def _send_error(e):
	"""The real reason for a refusal, in the user's language (contract v5.2 errors)."""
	given = pick_text(e.field("reason_text"))
	if given:
		return given
	if e.code == "channel_unavailable":
		return _("This channel cannot send now: {0}").format(reason_text(e.field("reason")))
	if e.code == "no_channel":
		why = [
			reason_text(r.get("reason"), r.get("reason_text"))
			for r in (e.field("reasons") or [])
			if isinstance(r, dict)
		]
		return _("No channel can reach this customer now: {0}").format(
			"; ".join(dict.fromkeys(w for w in why if w)) or "-"
		)
	if e.code in ("plan_locked", "no_email", "opted_out"):
		return reason_text(e.code)
	if e.code == "params_mismatch" and e.details.get("expected") is not None:
		return _("Template values do not match: {0} expected.").format(e.details["expected"])
	if e.status == 429:
		return _("Too many requests to Hadir Chat. Wait a minute and try again.")
	if e.code in SEND_ERRORS:
		return _(SEND_ERRORS[e.code])
	return _("Hadir Chat did not send it ({0}).").format(e.code or e.status)


@frappe.whitelist(methods=["POST"])
def send_through_pairing(
	doctype: str,
	name: str,
	channel: str,
	template_id: str = "",
	values: str = "",
	content: str = "",
	subject: str = "",
	attach: int = 1,
):
	"""Contract v5.2: «تلقائي» or the chosen channel. Hadir reads the phone or email from the record's own contact and
	attaches the record's PDF from ERPNext's own print format; nothing is uploaded from here."""
	import secrets

	frappe.only_for(["Hadir Send WhatsApp", "System Manager"])
	if doctype not in SEND_DOCTYPES:
		frappe.throw(_("Not available here."))
	frappe.has_permission(doctype, "read", doc=name, throw=True)
	channel = (channel or "").strip()
	if channel != AUTO and not channel.isdigit():
		frappe.throw(_("Choose where to send it."))
	partner = _record_partner(doctype, name)
	if not partner:
		frappe.throw(_("This record has no customer."))
	body = {
		"user": frappe.session.user,
		"partner": partner,
		"idempotency_key": secrets.token_hex(16),
		**check_send(doctype, name),
	}
	if channel == AUTO:
		body["channel"] = AUTO
	else:
		body["inbox_id"] = int(channel)
	text = (content or "").strip()[:4000]
	if template_id:
		body["template_id"] = template_id
		body["params"] = [v.strip() for v in (values or "").splitlines() if v.strip()]
	elif not text:
		frappe.throw(_("Write the message first."))
	if text:
		body["content"] = text
	if (subject or "").strip():
		body["subject"] = subject.strip()[:200]
	if int(attach or 0) and doctype in DOC_DOCTYPES:
		body["document"] = {"model": doctype, "id": name}
	try:
		answer = pairing.client().request("POST", "/api/v1/hadir/erpnext/messages", body)
	except HadirError as e:
		frappe.throw(_send_error(e))
	return {
		"status": answer.get("status"),
		"conversation_id": answer.get("conversation_id"),
		"channel": answer.get("channel"),
	}


# ---------------------------------------------------------------- links for customers (owner item 8, contract v4 §C)
@frappe.whitelist(methods=["POST"])
def customer_link(doctype: str, name: str):
	"""A quotation accept link or an invoice payment link, made and signed by Hadir: bound to the customer, the document
	and its amount, single use, and dead as soon as the document changes."""
	import secrets

	frappe.only_for(["Hadir Send WhatsApp", "System Manager"])
	frappe.has_permission(doctype, "read", doc=name, throw=True)
	if doctype == "Quotation":
		path, body = (
			f"/api/v1/hadir/erpnext/quotations/{frappe.utils.quote(name, safe='')}/accept_link",
			{"expires_in_days": 7},
		)
	elif doctype == "Sales Invoice":
		path, body = f"/api/v1/hadir/erpnext/invoices/{frappe.utils.quote(name, safe='')}/payment_link", {}
	else:
		frappe.throw(_("Not available here."))
	if not pairing.is_paired():
		frappe.throw(_("This site is not connected to Hadir Chat yet."))
	body.update(
		{"user": frappe.session.user, "idempotency_key": secrets.token_hex(16), **check_send(doctype, name)}
	)
	errors = {
		"not_open": "This document is no longer open.",
		"record_not_this_customer": "This document is not for this conversation's customer.",
		"document_required": "This template needs the document: tick «Attach the document (PDF)».",
		"unavailable": "ERPNext did not answer Hadir Chat in time; try again in a minute.",
		"system_refused": "ERPNext refused to let Hadir Chat read this document.",
		"no_gateway": "Payment links are not set up in Hadir Chat yet.",
		"not_allowed": "Hadir Chat does not allow this for your account.",
		"not_customer_document": "Only a confirmed customer document can be sent from ERPNext.",
		"payment_links_off": "Payment links are not set up in Hadir Chat yet.",
		"not_found": "Hadir Chat cannot find this document yet; try again in a minute.",
		"unknown_user": "Hadir Chat does not know your user yet: ask an administrator to press «Send my team again».",
	}
	try:
		answer = pairing.client().request("POST", path, body)
	except HadirError as e:
		if e.code == "no_payment_route":
			# Contract v5.4: which WhatsApp route is missing, in Hadir's words.
			frappe.throw(reason_text(e.field("reason"), e.field("reason_text")))
		frappe.throw(
			_(errors.get(e.code, "Hadir Chat did not make the link ({0}).")).format(e.code or e.status)
		)
	return {"url": answer.get("url"), "expires_at": answer.get("expires_at")}


# ---------------------------------------------------------------- contract v4.2: who may send, from which record
STOPPED = "Stopped: ask a Hadir Chat administrator."


def _customer_document(doctype, name):
	"""A confirmed customer document (v4.2), or the customer / lead itself."""
	if doctype in ("Customer", "Lead"):
		return True
	doc = frappe.get_doc(doctype, name)
	if doctype in ("Sales Invoice", "Sales Order", "Delivery Note", "POS Invoice"):
		return doc.docstatus == 1
	if doctype == "Quotation":
		return doc.docstatus == 1 and doc.status not in ("Lost", "Cancelled", "Expired")
	if doctype == "Payment Entry":
		return doc.docstatus == 1 and doc.payment_type == "Receive" and doc.party_type == "Customer"
	return False


def check_send(doctype, name):
	"""Before any send or link: not stopped in Hadir, a confirmed customer document, and the user can read it themselves.
	Returns the flags Hadir needs (record_checked, sender_role)."""
	if frappe.db.get_value("User", frappe.session.user, "hadir_link_state") == "blocked":
		frappe.throw(_(STOPPED))
	if not _customer_document(doctype, name):
		frappe.throw(_("Only a confirmed customer document can be sent from ERPNext."))
	frappe.has_permission(doctype, "read", doc=name, throw=True)
	roles = frappe.get_roles(frappe.session.user)
	return {
		"record_checked": True,
		"sender_role": "Hadir Send WhatsApp" in roles or "System Manager" in roles,
	}


@frappe.whitelist(methods=["POST"])
def update_order_address(sales_order: str, address: str) -> dict:
	"""M1 (module freeze 2026-12-30), Hadir's automation user only, while order_address_edit is on: a submitted Sales
	Order's shipping address can't be changed over REST, so the engine asks here. Only before anything is delivered,
	and only to an Address linked to the order's own customer."""
	from frappe.contacts.doctype.address.address import get_address_display

	if not pairing.is_bot(frappe.session.user) or "order_address_edit" not in (
		pairing.engine_setting("rights", []) or []
	):
		frappe.throw(_("Only Hadir Chat may ask for this."), frappe.PermissionError)
	so = frappe.get_doc("Sales Order", sales_order)
	so.check_permission("read")
	if so.docstatus == 2:
		return {"error": "cancelled"}
	if so.docstatus != 1:
		return {"error": "not_submitted"}
	delivered = frappe.db.sql(
		"""select 1 from `tabDelivery Note Item` dni join `tabDelivery Note` dn on dn.name = dni.parent
		   where dni.against_sales_order = %s and dn.docstatus = 1 limit 1""",
		so.name,
	)
	if delivered:
		return {"error": "delivered"}
	linked = frappe.db.exists(
		"Dynamic Link",
		{"parenttype": "Address", "parent": address, "link_doctype": "Customer", "link_name": so.customer},
	)
	if not linked:
		return {"error": "not_customer_address"}
	so.db_set("shipping_address_name", address, update_modified=True)
	so.db_set("shipping_address", get_address_display(address), update_modified=False)
	so.add_comment("Comment", _("Delivery address changed by Hadir Chat."))
	return {"ok": True, "address_name": address}


def _bot_with(*rights):
	if not pairing.is_bot(frappe.session.user):
		frappe.throw(_("Only Hadir Chat may ask for this."), frappe.PermissionError)
	listed = set(pairing.engine_setting("rights", []) or [])
	if not listed.intersection(rights) and pairing.refresh_rights_once():
		# Right after pairing the rights may not be here yet: fetched once, then checked again.
		listed = set(pairing.engine_setting("rights", []) or [])
	if not listed.intersection(rights):
		frappe.throw(_("Only Hadir Chat may ask for this."), frappe.PermissionError)


def _money_call(fn, **kwargs):
	"""One transaction: a refusal answers its code and rolls back everything, so nothing is written."""
	from . import money

	# A call that waited for another one's lock can get MariaDB 1020 «Record has changed since last read» (snapshot
	# isolation): rolled back and run once more, it then finds that one's entry and answers duplicate.
	for attempt in range(3):
		try:
			return fn(**kwargs)
		except money.Refused as e:
			frappe.db.rollback()
			return {"error": e.code, "message": e.message}
		except (frappe.QueryDeadlockError, frappe.QueryTimeoutError):
			frappe.db.rollback()
			if attempt == 2:
				return {"error": "unavailable", "message": "Busy, try again."}


@frappe.whitelist(methods=["POST"])
def register_payment(
	invoice: str,
	amount_minor: int,
	currency: str | None = None,
	currency_digits: int | None = None,
	payment_date: str | None = None,
	external_ref: str | None = None,
	allow_partial: int | bool = 1,
	reference_no: str | None = None,
	mode_of_payment: str | None = None,
	payment_account: str | None = None,
) -> dict:
	"""E11 (bank payments) and E1: one Payment Entry on one submitted Sales Invoice, as the ERPNext twin of the Odoo
	module's account.move.hadir_register_payment. external_ref must start HADIR-; the same one answers the same entry
	(duplicate: true). Refusals: not_found, currency_mismatch, invalid_amount, period_closed, no_account, memo_not_hadir,
	cancelled_before (the merchant cancelled the entry with this reference), currency_digits_required (the decimals Hadir used
	for amount_minor are required, owner 2026-12-31); the answer echoes currency_digits."""
	from . import money

	_bot_with("order_mark_paid", "payment_record", "bank_payments")
	if not (external_ref or "").startswith(money.HADIR_PREFIX):
		return {"error": "memo_not_hadir", "message": "The reference must start with HADIR-."}
	partial = allow_partial not in (0, "0", False, "false", "False")
	return _money_call(
		money.record_payment,
		invoice=invoice,
		amount_minor=int(amount_minor),
		currency=currency,
		currency_digits=currency_digits,
		payment_date=payment_date,
		external_ref=external_ref,
		allow_partial=partial,
		reference_no=reference_no,
		mode_of_payment=mode_of_payment,
		payment_account=payment_account,
	)


@frappe.whitelist(methods=["POST"])
def cancel_payment(external_ref: str) -> dict:
	"""Undo of Hadir's own payment only (the HADIR- reference it was made with); already cancelled answers fine. The
	bot has no cancel right on Payment Entry: this is the only way it cancels one."""
	from . import money

	_bot_with("payment_cancel_own")
	return _money_call(money.cancel_payment, external_ref=external_ref)


IMAGE_SIZES = (128, 256, 512, 1024)


@frappe.whitelist(methods=["GET", "POST"])
def product_image(item: str, size: int = 512) -> dict:
	"""A product's image for Hadir (owner, 2026-12-31, agreed with Session 4): products not published on a website can
	still go to a customer as a card, and Hadir needs their picture. Only the image of an enabled sales item: never a
	price list rate for buying, a valuation or a cost. {mimetype, data (base64), write_date} or
	{error: not_found | not_for_sale | no_image}. Hadir's own users only (the read-only AI user or the automation user)."""
	from . import pairing

	user = frappe.session.user
	if user not in pairing.AI_USERS and not pairing.is_bot(user):
		frappe.throw(_("Only Hadir Chat may ask for this."), frappe.PermissionError)
	if not item or not frappe.db.exists("Item", item):
		return {"error": "not_found"}
	row = frappe.db.get_value("Item", item, ["disabled", "is_sales_item", "image", "modified"], as_dict=True)
	if row.disabled or not row.is_sales_item:
		return {"error": "not_for_sale"}
	if not row.image:
		return {"error": "no_image"}
	file_name = frappe.db.get_value("File", {"file_url": row.image}, "name")
	if not file_name:
		return {"error": "no_image"}
	try:
		content = frappe.get_doc("File", file_name).get_content()
	except Exception:
		return {"error": "no_image"}
	if isinstance(content, str):
		content = content.encode()
	return _image_answer(content, int(size or 512), row.modified)


def _image_answer(content, size, modified):
	import base64
	import io

	from PIL import Image

	size = max((s for s in IMAGE_SIZES if s <= size), default=128)
	try:
		img = Image.open(io.BytesIO(content))
		img.load()
	except Exception:
		return {"error": "no_image"}
	if max(img.size) > size:
		img.thumbnail((size, size))
	fmt = "PNG" if img.mode in ("RGBA", "LA", "P") else "JPEG"
	if fmt == "JPEG" and img.mode != "RGB":
		img = img.convert("RGB")
	buf = io.BytesIO()
	img.save(buf, format=fmt, optimize=True, **({"quality": 85} if fmt == "JPEG" else {}))
	return {
		"mimetype": "image/png" if fmt == "PNG" else "image/jpeg",
		"data": base64.b64encode(buf.getvalue()).decode(),
		"write_date": modified.isoformat() if hasattr(modified, "isoformat") else str(modified),
	}


@frappe.whitelist(methods=["GET"])
def customers_page(cursor: str | None = None, limit: int = 200, updated_since: str | None = None):
	"""Every customer, a page at a time, for Hadir's contacts (hadir_erpnext.customers; Hadir's users only)."""
	from . import customers

	return customers.customers_page(cursor=cursor, limit=limit, updated_since=updated_since)
