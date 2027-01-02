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
from frappe.utils import get_datetime, get_url, now_datetime, strip_html_tags

PAGE_BATCH = 50
PAGE_TEXT = 20000
PAGE_BYTES = 1_500_000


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


def _page_public(page, now=None):
	"""Only a page EVERY visitor can open is learned (owner, 2027-01-01): published and inside its start/end dates.
	Anything else, drafts included: its id only, never its text."""
	if not page.get("published"):
		return False
	now = now or now_datetime()
	start, end = page.get("start_date"), page.get("end_date")
	if start and get_datetime(start) > now:
		return False
	return not (end and get_datetime(end) <= now)


def _page_row(page, now=None):
	route = (page.get("route") or "").lstrip("/")
	row = {
		"external_id": f"Web Page:{page.name}",
		"url": get_url("/" + route),
		"updated_at": get_datetime(page.get("modified")).isoformat() if page.get("modified") else None,
	}
	if not _page_public(page, now):
		return dict(row, title="", body_text="", deleted=True)
	text = strip_html_tags(page.get("main_section") or page.get("main_section_html") or "").strip()[
		:PAGE_TEXT
	]
	return dict(row, title=page.get("title") or page.name, body_text=text, deleted=False)


def send_pages(rows):
	"""At most 50 rows and about 1.5 MB a call (Hadir takes 2 MB)."""
	client = _settings().client()
	batch, size = [], 0
	for row in rows:
		weight = len(json.dumps(row, ensure_ascii=False).encode())
		if batch and (len(batch) >= PAGE_BATCH or size + weight > PAGE_BYTES):
			client.request("POST", "/api/v1/hadir/erpnext/knowledge/pages", {"pages": batch})
			batch, size = [], 0
		batch.append(row)
		size += weight
	if batch:
		client.request("POST", "/api/v1/hadir/erpnext/knowledge/pages", {"pages": batch})


PAGE_FIELDS = [
	"name",
	"route",
	"title",
	"main_section",
	"main_section_html",
	"published",
	"start_date",
	"end_date",
	"modified",
]


# One scan reads the pages in steps of this many, until every changed page is sent (owner, 2027-01-02).
PAGES_PER_STEP = 500


def push_pages():
	"""Every Web Page changed since the last scan, in steps of PAGES_PER_STEP, until none is left: the first scan
	sends every page, not only the first 500 (owner, 2027-01-02). A page not for every visitor goes as «forget it»
	only (_page_row). A step Hadir does not take stops the scan; the next heartbeat starts again from the same point
	(Hadir keeps the last copy of each page, so a page sent twice changes nothing)."""
	if not _settings().is_paired() or not frappe.db.exists("DocType", "Web Page"):
		return 0
	since = frappe.db.get_default("hadir_erpnext_pages_pushed_at")
	now = now_datetime()
	or_filters = None
	if since:
		# Changed since the last push, or a start/end date passed since then without any edit.
		or_filters = [
			["modified", ">", since],
			["start_date", "between", [since, now]],
			["end_date", "between", [since, now]],
		]
	sent, newest = 0, []
	while True:
		pages = frappe.get_all(
			"Web Page",
			or_filters=or_filters,
			fields=PAGE_FIELDS,
			order_by="modified asc, name asc",
			limit_start=sent,
			limit_page_length=PAGES_PER_STEP,
		)
		if not pages:
			break
		try:
			send_pages([_page_row(page, now) for page in pages])
		except Exception as e:  # Hadir not ready or unreachable: the next heartbeat starts again
			frappe.logger("hadir_erpnext").info(f"web pages not sent yet ({type(e).__name__})")
			return sent
		sent += len(pages)
		newest += [page.modified for page in pages]
		if len(pages) < PAGES_PER_STEP:
			break
	if sent:
		frappe.db.set_default("hadir_erpnext_pages_pushed_at", str(max([*newest, now])))
	return sent


def page_changed(doc, method=None):
	"""A Web Page saved: sent at once, so one that stops being public is forgotten now (best effort; the
	heartbeat's scan sends what this misses)."""
	if not _settings().is_paired():
		return
	try:
		send_pages([_page_row(doc)])
	except Exception as e:
		frappe.logger("hadir_erpnext").info(f"changed web page not sent ({type(e).__name__})")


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
					"title": "",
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
