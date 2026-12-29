import json

import frappe
from frappe import _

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
	customer = doc.get("customer") or doc.get("party_name")
	return frappe.get_doc("Customer", customer) if customer else None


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


def guard_opt_in(doc, method=None):
	"""User validate: only the employee turns on «Use Hadir Chat with my ERPNext access»;
	turning it off revokes the key the app made for them."""
	before = doc.get_doc_before_save()
	was = bool(before and before.get("hadir_key_opt_in"))
	now = bool(doc.get("hadir_key_opt_in"))
	if now and not was and frappe.session.user != doc.name and not frappe.flags.in_install:
		frappe.throw(_("Only {0} can turn this on for themselves.").format(doc.name), frappe.PermissionError)
	if was and not now:
		from .pairing import forget_member

		forget_member(doc.name)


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
		filters={"reference_doctype": "Sales Invoice", "reference_docname": name, "expires_on": [">", nowdate()],
		         "owner": ["in", pairing._share_key_owners()]},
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