"""Every customer, a page at a time, for Hadir's contacts (owner, 2027-01-02; contract with the engine, 4.11).

GET hadir_erpnext.api.customers_page(cursor=None, limit=200, updated_since=None) →
{"customers": [{id, name, phone, mobile, email, company_name, updated_at}], "next_cursor": str | None}

Customers only: the Customer doctype (never a Supplier or an Employee), enabled, and never an internal customer
(the company's own other companies). Ordered by the last change, then name, so pages never skip or repeat one.
Hadir's read-only AI user or its automation user only."""

from datetime import datetime, timezone

import frappe
from frappe import _

MAX_PAGE = 200


def _since(value):
	"""An ISO-8601 time (Z, an offset, or naive) as the site's naive datetime in UTC, or None."""
	if not value:
		return None
	moment = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
	if moment.tzinfo:
		moment = moment.astimezone(timezone.utc).replace(tzinfo=None)  # noqa: UP017 -- runs on Python 3.10 too
	return moment


def _iso(moment):
	return moment.replace(microsecond=0).isoformat() + "Z" if moment else None


def _may_ask():
	from .pairing import AI_ROLE, AUTOMATION_ROLE

	roles = set(frappe.get_roles())
	if not roles & {AI_ROLE, AUTOMATION_ROLE}:
		frappe.throw(_("Only Hadir Chat may ask for this."), frappe.PermissionError)


def customers_page(cursor=None, limit=MAX_PAGE, updated_since=None):
	_may_ask()
	size = max(1, min(int(limit or MAX_PAGE), MAX_PAGE))
	from frappe.query_builder.functions import IfNull

	meta = frappe.get_meta("Customer")
	has_phone = meta.has_field("phone")
	C = frappe.qb.DocType("Customer")
	columns = [C.name, C.customer_name, C.customer_type, C.mobile_no, C.email_id, C.modified]
	query = frappe.qb.from_(C).select(*columns, *([C.phone] if has_phone else [])).where(C.disabled == 0)
	if meta.has_field("is_internal_customer"):
		query = query.where(IfNull(C.is_internal_customer, 0) == 0)
	since = _since(updated_since)
	if since:
		query = query.where(C.modified >= since)
	if cursor:
		stamp, _sep, last_name = str(cursor).rpartition("|")
		after = _since(stamp)
		query = query.where((C.modified > after) | ((C.modified == after) & (C.name > last_name)))
	rows = query.orderby(C.modified).orderby(C.name).limit(size + 1).run(as_dict=True)
	page, more = rows[:size], len(rows) > size
	customers = [
		{
			"id": row.name,
			"name": row.customer_name or None,
			"phone": (row.get("phone") or None) if has_phone else None,
			"mobile": row.mobile_no or None,
			"email": row.email_id or None,
			"company_name": (row.customer_name or None) if row.customer_type == "Company" else None,
			"updated_at": _iso(row.modified),
		}
		for row in page
	]
	last = page[-1] if more else None
	return {
		"customers": customers,
		# The exact time, microseconds kept: a rounded one would match the same customers again.
		"next_cursor": f"{last.modified.isoformat()}|{last.name}" if last else None,
	}
