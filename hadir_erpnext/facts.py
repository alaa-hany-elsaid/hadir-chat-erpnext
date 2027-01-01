"""What «حاضر AI» learns from ERPNext by itself (the «حاضر AI» one-action setup, owner 2027-01-01).

- The default company: name, address, phone, email, website and the time zone → PUT /api/v1/hadir/erpnext/company
  (Hadir's company profile; a field the merchant edited in Hadir is never overwritten there). Sent after pairing
  and whenever it changed (checked on every heartbeat, and when the Company is saved).
- Published Web Pages (the Website module) → POST /api/v1/hadir/erpnext/knowledge/pages, at most 50 a call: what
  changed since the last push; an unpublished or deleted page as `deleted`. Hadir keeps each page by external_id
  and learns it again only when the text changed.
- Products: nothing new; the Bin hints already have Hadir read an item again.

Hadir answers 404 until its side is live: nothing is marked sent then, and the next heartbeat tries again.
"""

import hashlib
import json

import frappe
from frappe.utils import get_url, strip_html_tags

PAGE_BATCH = 50
PAGE_TEXT = 20000


def _settings():
	from hadir_erpnext import pairing

	return pairing


def _address(company):
	name = frappe.db.get_value(
		"Dynamic Link",
		{"link_doctype": "Company", "link_name": company, "parenttype": "Address"},
		"parent",
	)
	if not name:
		return ""
	row = frappe.db.get_value(
		"Address", name, ["address_line1", "address_line2", "city", "state", "country"], as_dict=True
	)
	return ", ".join(value for value in (row or {}).values() if value)


def company_facts():
	pairing = _settings()
	default = pairing._default_company() or {}
	name = default.get("name")
	if not name:
		return None
	row = (
		frappe.db.get_value("Company", name, ["company_name", "phone_no", "email", "website"], as_dict=True)
		or {}
	)
	return {
		"name": row.get("company_name") or name,
		"address": _address(name),
		"phone": row.get("phone_no") or "",
		"email": row.get("email") or "",
		"website": row.get("website") or "",
		"time_zone": pairing._time_zone(),
	}


def push_company():
	pairing = _settings()
	if not pairing.is_paired():
		return False
	facts = company_facts()
	if facts is None:
		return False
	digest = hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()
	if digest == (frappe.db.get_default("hadir_erpnext_company_digest") or ""):
		return False
	try:
		pairing.client().request("PUT", "/api/v1/hadir/erpnext/company", facts)
	except Exception as e:  # Hadir not ready or unreachable: the next heartbeat tries again
		frappe.logger("hadir_erpnext").info(f"company facts not sent yet ({type(e).__name__})")
		return False
	frappe.db.set_default("hadir_erpnext_company_digest", digest)
	return True


def _page_row(page):
	route = (page.get("route") or "").lstrip("/")
	return {
		"external_id": f"Web Page:{page.name}",
		"url": get_url("/" + route),
		"title": page.get("title") or page.name,
		"body_text": strip_html_tags(page.get("main_section") or page.get("main_section_html") or "").strip()[
			:PAGE_TEXT
		],
		"updated_at": page.modified.isoformat() if page.get("modified") else None,
		"deleted": not page.get("published"),
	}


def send_pages(rows):
	client = _settings().client()
	for start in range(0, len(rows), PAGE_BATCH):
		client.request(
			"POST", "/api/v1/hadir/erpnext/knowledge/pages", {"pages": rows[start : start + PAGE_BATCH]}
		)


def push_pages():
	if not _settings().is_paired() or not frappe.db.exists("DocType", "Web Page"):
		return 0
	since = frappe.db.get_default("hadir_erpnext_pages_pushed_at")
	filters = {"modified": [">", since]} if since else {}
	pages = frappe.get_all(
		"Web Page",
		filters=filters,
		fields=["name", "route", "title", "main_section", "main_section_html", "published", "modified"],
		order_by="modified asc",
		limit_page_length=500,
	)
	if not pages:
		return 0
	try:
		send_pages([_page_row(page) for page in pages])
	except Exception as e:  # Hadir not ready or unreachable: the next heartbeat tries again
		frappe.logger("hadir_erpnext").info(f"web pages not sent yet ({type(e).__name__})")
		return 0
	frappe.db.set_default("hadir_erpnext_pages_pushed_at", str(max(page.modified for page in pages)))
	return len(pages)


def page_deleted(doc, method=None):
	"""A Web Page deleted in ERPNext: Hadir forgets it at once (best effort; the flag is the page gone)."""
	if not _settings().is_paired():
		return
	try:
		send_pages(
			[
				{
					"external_id": f"Web Page:{doc.name}",
					"url": get_url("/" + (doc.route or "").lstrip("/")),
					"title": doc.title or doc.name,
					"body_text": "",
					"updated_at": None,
					"deleted": True,
				}
			]
		)
	except Exception as e:
		frappe.logger("hadir_erpnext").info(f"deleted web page not sent ({type(e).__name__})")


def company_changed(doc, method=None):
	frappe.enqueue("hadir_erpnext.facts.push_company", enqueue_after_commit=True)


def push_learning():
	"""After pairing and on every heartbeat: the company record and the pages that changed."""
	push_company()
	push_pages()
