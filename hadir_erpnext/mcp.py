"""MCP for Hadir Chat.

POST /api/method/hadir_erpnext.mcp.handle, JSON-RPC 2.0 (Streamable HTTP, JSON answers). Auth:
X-Hadir-Frappe-Token: <api_key>:<api_secret>, an employee's own key; every tool runs as THAT user.
"""

import hmac
import json

import frappe
from frappe.utils import flt
from frappe.utils.password import get_decrypted_password

PROTOCOL = "2025-06-18"


MINOR3 = ("KWD", "BHD", "OMR", "JOD", "TND")


def _m(amount, currency):
	"""Integer minor units + ISO currency, as the contract says."""
	return {
		"amount_minor": round(flt(amount) * 10 ** (3 if currency in MINOR3 else 2)),
		"currency": currency,
	}


def _user_from_token():
	token = frappe.get_request_header("X-Hadir-Frappe-Token") or ""
	if ":" not in token:
		return None
	key, secret = token.split(":", 1)
	user = frappe.db.get_value("User", {"api_key": key, "enabled": 1}, "name")
	if not user:
		return None
	stored = get_decrypted_password("User", user, "api_secret", raise_exception=False) or ""
	return user if stored and hmac.compare_digest(stored, secret) else None


# ---------------------------------------------------------------- tools
def search_customers(a):
	q = f"%{a.get('query') or ''}%"
	return frappe.get_list(
		"Customer",
		or_filters={"customer_name": ["like", q], "mobile_no": ["like", q], "email_id": ["like", q]},
		fields=["name", "customer_name", "mobile_no", "email_id"],
		limit=20,
	)


def customer_summary(a):
	"""Outstanding and overdue amounts per currency: invoices in different currencies are never added
	together. `outstanding` / `overdue` keep their v1 shape for the customer's own currency (only
	invoices in that currency); `by_currency` lists every currency the customer owes in."""
	c = a["customer"]
	frappe.has_permission("Customer", "read", doc=c, throw=True)
	currency = frappe.db.get_value("Customer", c, "default_currency") or frappe.defaults.get_global_default(
		"currency"
	)
	invoices = frappe.get_list(
		"Sales Invoice",
		filters={"customer": c, "docstatus": 1, "outstanding_amount": [">", 0]},
		fields=["outstanding_amount", "due_date", "currency"],
	)
	today = frappe.utils.getdate()
	totals = {}
	for i in invoices:
		cur = i.currency or currency
		row = totals.setdefault(cur, {"outstanding": 0.0, "overdue": 0.0})
		row["outstanding"] += flt(i.outstanding_amount)
		if i.due_date and i.due_date < today:
			row["overdue"] += flt(i.outstanding_amount)
	own = totals.get(currency, {"outstanding": 0.0, "overdue": 0.0})
	orders = frappe.get_list(
		"Sales Order",
		filters={"customer": c},
		fields=["name", "status", "grand_total", "currency", "transaction_date"],
		order_by="transaction_date desc",
		limit=5,
	)
	return {
		"customer": c,
		"outstanding": _m(own["outstanding"], currency),
		"overdue": _m(own["overdue"], currency),
		"by_currency": [
			{"outstanding": _m(v["outstanding"], cur), "overdue": _m(v["overdue"], cur)} for cur, v in sorted(totals.items())
		],
		"last_orders": [
			{
				"name": o.name,
				"status": o.status,
				"total": _m(o.grand_total, o.currency),
				"date": str(o.transaction_date),
			}
			for o in orders
		],
	}


def search_items(a):
	q = f"%{a.get('query') or ''}%"
	return frappe.get_list(
		"Item",
		or_filters={"item_name": ["like", q], "item_code": ["like", q]},
		fields=["item_code", "item_name", "stock_uom"],
		limit=min(int(a.get("limit") or 10), 50),
	)


def item_stock(a):
	return frappe.get_list(
		"Bin", filters={"item_code": a["item_code"]}, fields=["warehouse", "actual_qty", "projected_qty"]
	)


def order_status(a):
	so = frappe.get_doc("Sales Order", a["sales_order"])
	so.check_permission("read")
	return {
		"name": so.name,
		"status": so.status,
		"per_delivered": so.per_delivered,
		"per_billed": so.per_billed,
		"total": _m(so.grand_total, so.currency),
	}


def list_invoices(a):
	filters = {"customer": a["customer"], "docstatus": 1}
	if a.get("status"):
		filters["status"] = a["status"]
	return [
		{
			"name": i.name,
			"status": i.status,
			"total": _m(i.grand_total, i.currency),
			"due": _m(i.outstanding_amount, i.currency),
			"due_on": str(i.due_date or ""),
		}
		for i in frappe.get_list(
			"Sales Invoice",
			filters=filters,
			fields=["name", "status", "grand_total", "outstanding_amount", "currency", "due_date"],
			limit=20,
		)
	]


def share_link(a):
	from .api import invoice_share_link

	return invoice_share_link(a["invoice"])


def list_quotations(a):
	return [
		{
			"name": q.name,
			"status": q.status,
			"total": _m(q.grand_total, q.currency),
			"valid_till": str(q.valid_till or ""),
		}
		for q in frappe.get_list(
			"Quotation",
			filters={"party_name": a["customer"], "docstatus": ["<", 2]},
			fields=["name", "status", "grand_total", "currency", "valid_till"],
			limit=20,
		)
	]


def list_opportunities(a):
	filters = {"party_name": a["customer"]} if a.get("customer") else {}
	return frappe.get_list(
		"Opportunity", filters=filters, fields=["name", "status", "opportunity_amount", "currency"], limit=20
	)


def create_quotation(a):
	q = frappe.get_doc(
		{
			"doctype": "Quotation",
			"quotation_to": "Customer",
			"party_name": a["customer"],
			"items": [
				{"item_code": i["item_code"], "qty": flt(i.get("qty") or 1)} for i in a.get("items") or []
			],
		}
	)
	q.insert()
	return {"name": q.name, "total": _m(q.grand_total, q.currency)}


def submit_sales_order(a):
	so = frappe.get_doc("Sales Order", a["sales_order"])
	so.submit()
	return {"name": so.name, "status": so.status}


def cancel_sales_order(a):
	so = frappe.get_doc("Sales Order", a["sales_order"])
	so.cancel()
	return {"name": so.name, "status": so.status}


def create_lead(a):
	lead = frappe.get_doc(
		{
			"doctype": "Lead",
			"lead_name": a["lead_name"],
			"mobile_no": a.get("mobile_no"),
			"email_id": a.get("email_id"),
		}
	)
	lead.insert()
	return {"name": lead.name}


def add_comment(a):
	doc = frappe.get_doc(a["doctype"], a["name"])
	doc.check_permission("read")
	c = doc.add_comment("Comment", a["content"])
	return {"name": c.name}


class ToolRefused(Exception):
	"""A staff tool that cannot run here, answered as a tool error with a stable code."""

	def __init__(self, code, message):
		super().__init__(message)
		self.code = code


def _from_minor(amount_minor, currency):
	return flt(amount_minor) / 10 ** (3 if currency in MINOR3 else 2)


def _minor(amount, currency):
	return round(flt(amount) * 10 ** (3 if currency in MINOR3 else 2))


def _note(doctype, name, a):
	"""The engine's audit note («تمّت من حاضر بواسطة <الاسم>», contract v4.1 §2), as a comment on the record."""
	if a.get("note"):
		frappe.get_doc(doctype, name).add_comment("Comment", str(a["note"])[:500])


def hold_stock(a):
	"""Reserve stock for a sales order (Stock Reservation Entry, ERPNext 15+). Run by Hadir on the automation
	user after a staff member allowed to write confirmed it in Hadir (v4.1 §2)."""
	if not frappe.db.exists("DocType", "Stock Reservation Entry"):
		raise ToolRefused("unsupported", "This ERPNext has no stock reservation.")
	if not a.get("sales_order"):
		raise ToolRefused("needs_sales_order", "ERPNext reserves stock against a sales order.")
	so = frappe.get_doc("Sales Order", a["sales_order"])
	if not frappe.db.get_single_value("Stock Settings", "enable_stock_reservation"):
		raise ToolRefused("reservation_off", "Stock reservation is off in Stock Settings.")
	row = next((i for i in so.items if i.item_code == a["item_code"]), None)
	if not row:
		raise ToolRefused("not_found", "That item is not on the sales order.")
	qty = flt(a.get("qty") or row.qty)
	so.create_stock_reservation_entries(
		items_details=[
			{
				"sales_order_item": row.name,
				"item_code": row.item_code,
				"warehouse": a.get("warehouse") or row.warehouse,
				"qty_to_reserve": qty,
			}
		],
		notify=False,
	)
	_note("Sales Order", so.name, a)
	return {"sales_order": so.name, "item_code": row.item_code, "reserved_qty": qty}


def confirm_delivery(a):
	"""Make and submit the Delivery Note of a sales order, or submit a draft Delivery Note (exactly one)."""
	if bool(a.get("sales_order")) == bool(a.get("delivery_note")):
		raise ToolRefused("invalid_args", "Give exactly one of sales_order or delivery_note.")
	if a.get("delivery_note"):
		dn = frappe.get_doc("Delivery Note", a["delivery_note"])
	else:
		from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

		frappe.has_permission("Sales Order", "read", doc=a["sales_order"], throw=True)
		dn = make_delivery_note(a["sales_order"])
		dn.insert()
	dn.submit()
	_note("Delivery Note", dn.name, a)
	return {"delivery_note": dn.name, "status": dn.status}


def record_payment(a):
	"""Record a customer's payment on an invoice (Payment Entry, submitted), in the invoice's own currency. v2 (module
	freeze 2026-12-30): optional payment_date / external_ref / allow_partial / mode_of_payment; a payment already made
	for the same external_ref is returned (duplicate: true) and nothing new is booked; the invoice is locked meanwhile."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	inv = frappe.get_doc("Sales Invoice", a["invoice"])
	inv.check_permission("read")
	if inv.docstatus != 1 or inv.is_return:
		raise ToolRefused("not_found", "No submitted customer invoice with that name.")
	if a.get("currency") and a["currency"] != inv.currency:
		raise ToolRefused("currency_mismatch", "The payment must be in the invoice's currency.")
	frappe.db.sql("select name from `tabSales Invoice` where name = %s for update", inv.name)
	ref = (a.get("external_ref") or "")[:140]
	if ref:
		found = frappe.db.get_value("Payment Entry", {"hadir_external_ref": ref, "docstatus": 1}, "name")
		if found:
			return _payment_answer(frappe.get_doc("Payment Entry", found), inv, True)
	amount = _from_minor(a["amount_minor"], inv.currency)
	open_amount = flt(inv.outstanding_amount)
	if amount <= 0 or amount > open_amount + 0.005:
		raise ToolRefused("invalid_amount", "The amount must be above zero and at most the outstanding amount.")
	if a.get("allow_partial") is False and abs(amount - open_amount) > 0.005:
		raise ToolRefused("invalid_amount", "This payment must close the invoice.")
	bank = None
	if not a.get("mode_of_payment"):
		bank = frappe.db.get_value("Account", {"company": inv.company, "account_type": "Bank", "is_group": 0}, "name") \
			if not frappe.get_cached_value("Company", inv.company, "default_bank_account") else \
			frappe.get_cached_value("Company", inv.company, "default_bank_account")
		if not bank:
			raise ToolRefused("no_account", "The invoice's company has no bank account.")
	pe = get_payment_entry("Sales Invoice", inv.name, party_amount=amount, bank_account=bank)
	if a.get("mode_of_payment"):
		pe.mode_of_payment = a["mode_of_payment"]
	pe.paid_amount = pe.received_amount = amount
	for row in pe.references:
		row.allocated_amount = amount
	date = a.get("payment_date") or frappe.utils.nowdate()
	pe.posting_date = date
	pe.reference_no = a.get("reference_no") or ref or pe.reference_no or inv.name
	pe.reference_date = a.get("reference_date") or date
	if ref:
		pe.hadir_external_ref = ref
	try:
		pe.insert()
		pe.submit()
	except Exception as e:  # noqa: BLE001 -- a closed period refuses with its own class; nothing stays behind
		frappe.db.rollback()
		if "ClosedAccountingPeriod" in type(e).__name__ or "closed" in str(e).lower():
			raise ToolRefused("period_closed", "That date is in a closed accounting period.") from None
		raise
	_note("Payment Entry", pe.name, a)
	return _payment_answer(pe, inv, False)


def _payment_answer(pe, inv, duplicate):
	inv.reload()
	return {"payment_id": pe.name, "payment_name": pe.name, "invoice": inv.name, "amount_minor": _minor(pe.paid_amount, inv.currency),
	        "currency": inv.currency, "outstanding_minor": _minor(inv.outstanding_amount, inv.currency), "payment_state": inv.status,
	        "duplicate": duplicate, "payment_entry": pe.name, "amount": _m(pe.paid_amount, inv.currency)}


def create_customer(a):
	"""Create a customer from a Hadir conversation (v4.1 §2 staff write)."""
	doc = frappe.get_doc(
		{
			"doctype": "Customer",
			"customer_name": a["customer_name"],
			"customer_type": a.get("customer_type") or "Individual",
			"mobile_no": a.get("mobile_no"),
			"email_id": a.get("email_id"),
		}
	)
	doc.insert()
	_note("Customer", doc.name, a)
	return {"customer": doc.name}


def _s(props, required=()):
	return {"type": "object", "properties": props, "required": list(required)}


S, I, N = {"type": "string"}, {"type": "integer"}, {"type": "number"}
TOOLS = {
	"erpnext.search_customers": (search_customers, "read", "Find customers", _s({"query": S}, ["query"])),
	"erpnext.customer_summary": (
		customer_summary,
		"read",
		"A customer's outstanding, overdue and last orders",
		_s({"customer": S}, ["customer"]),
	),
	"erpnext.search_items": (search_items, "read", "Find items", _s({"query": S, "limit": I}, ["query"])),
	"erpnext.item_stock": (
		item_stock,
		"read",
		"Stock of one item per warehouse",
		_s({"item_code": S}, ["item_code"]),
	),
	"erpnext.order_status": (
		order_status,
		"read",
		"A sales order's status",
		_s({"sales_order": S}, ["sales_order"]),
	),
	"erpnext.list_invoices": (
		list_invoices,
		"read",
		"A customer's invoices",
		_s({"customer": S, "status": S}, ["customer"]),
	),
	"erpnext.invoice_share_link": (
		share_link,
		"read",
		"A share link to an invoice's PDF",
		_s({"invoice": S}, ["invoice"]),
	),
	"erpnext.list_quotations": (
		list_quotations,
		"read",
		"A customer's quotations",
		_s({"customer": S}, ["customer"]),
	),
	"erpnext.list_opportunities": (list_opportunities, "read", "Opportunities", _s({"customer": S})),
	"erpnext.create_quotation": (
		create_quotation,
		"write",
		"Create a quotation",
		_s(
			{
				"customer": S,
				"items": {"type": "array", "items": _s({"item_code": S, "qty": N}, ["item_code"])},
			},
			["customer", "items"],
		),
	),
	"erpnext.submit_sales_order": (
		submit_sales_order,
		"write",
		"Submit a sales order",
		_s({"sales_order": S}, ["sales_order"]),
	),
	"erpnext.cancel_sales_order": (
		cancel_sales_order,
		"write",
		"Cancel a sales order",
		_s({"sales_order": S}, ["sales_order"]),
	),
	"erpnext.create_lead": (
		create_lead,
		"write",
		"Create a lead",
		_s({"lead_name": S, "mobile_no": S, "email_id": S}, ["lead_name"]),
	),
	"erpnext.hold_stock": (
		hold_stock,
		"write",
		"Staff (confirmed in Hadir): reserve stock for a sales order",
		_s({"item_code": S, "qty": N, "warehouse": S, "sales_order": S, "idempotency_key": S, "note": S}, ["item_code", "qty", "idempotency_key"]),
	),
	"erpnext.confirm_delivery": (
		confirm_delivery,
		"write",
		"Staff (confirmed in Hadir): make and submit the delivery note",
		_s({"sales_order": S, "delivery_note": S, "idempotency_key": S, "note": S}, ["idempotency_key"]),
	),
	"erpnext.record_payment": (
		record_payment,
		"write",
		"Staff (confirmed in Hadir): record a customer payment on an invoice",
		_s(
			{"invoice": S, "amount_minor": I, "currency": S, "mode_of_payment": S, "reference_no": S, "reference_date": S,
			 "payment_date": S, "external_ref": S, "allow_partial": {"type": "boolean"}, "idempotency_key": S, "note": S},
			["invoice", "amount_minor", "currency", "idempotency_key"],
		),
	),
	"erpnext.create_customer": (
		create_customer,
		"write",
		"Staff (confirmed in Hadir): create a customer",
		_s({"customer_name": S, "customer_type": S, "mobile_no": S, "email_id": S, "idempotency_key": S, "note": S}, ["customer_name", "idempotency_key"]),
	),
	"erpnext.add_comment": (
		add_comment,
		"write",
		"Add a comment to a document",
		_s({"doctype": S, "name": S, "content": S}, ["doctype", "name", "content"]),
	),
}


STAFF_TOOLS = {"erpnext.hold_stock", "erpnext.confirm_delivery", "erpnext.record_payment", "erpnext.create_customer"}


def _reply(payload, status=200):
	# A raw JSON-RPC body, not Frappe's {"message": …} wrapper: MCP clients read it as is.
	from werkzeug.wrappers import Response

	return Response(
		json.dumps(payload, ensure_ascii=False, default=str), status=status, content_type="application/json"
	)


# Guest by design: MCP clients send an API key, not a session. Without a valid key the call is
# refused (401); with one, it runs as that key's user and with that user's permissions only.
@frappe.whitelist(allow_guest=True, methods=["POST"])  # nosemgrep: guest-whitelisted-method
def handle():
	user = _user_from_token()
	if not user:
		return _reply(
			{"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": "unauthorized"}}, 401
		)
	frappe.set_user(user)  # nosemgrep: frappe-setuser
	try:
		msg = json.loads(frappe.request.get_data(as_text=True) or "{}")
	except ValueError:
		return _reply(
			{"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}, 400
		)
	mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
	if method == "initialize":
		return _reply(
			{
				"jsonrpc": "2.0",
				"id": mid,
				"result": {
					"protocolVersion": PROTOCOL,
					"capabilities": {"tools": {}},
					"serverInfo": {"name": "hadir-erpnext", "version": "0.1.0"},
				},
			}
		)
	if method and method.startswith("notifications/"):
		return _reply({}, 202)
	if method == "tools/list":
		return _reply(
			{
				"jsonrpc": "2.0",
				"id": mid,
				"result": {
					"tools": [
						{
							"name": n,
							"description": d,
							"inputSchema": schema,
							"annotations": {"readOnlyHint": kind == "read"},
						}
						for n, (_f, kind, d, schema) in TOOLS.items()
					]
				},
			}
		)
	if method == "tools/call":
		tool = TOOLS.get(params.get("name"))
		if not tool:
			return _reply({"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "unknown tool"}})
		args = params.get("arguments") or {}
		staff_tool = params.get("name") in STAFF_TOOLS
		cache_key = None
		if staff_tool:
			if not args.get("idempotency_key"):
				return _reply({"jsonrpc": "2.0", "id": mid, "result": {"isError": True, "content": [
					{"type": "text", "text": json.dumps({"error": "idempotency_key_required", "message": "idempotency_key is required"})}]}})
			cache_key = f"hadir_tool:{frappe.session.user}:{params.get('name')}:{args['idempotency_key'][:64]}"
			done = frappe.cache().get_value(cache_key)
			if done:
				return _reply({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": done}]}})
		try:
			result = tool[0](args)
		except ToolRefused as e:
			frappe.db.rollback()
			return _reply(
				{
					"jsonrpc": "2.0",
					"id": mid,
					"result": {
						"isError": True,
						"content": [{"type": "text", "text": json.dumps({"error": e.code, "message": str(e)})}],
					},
				}
			)
		except (
			frappe.PermissionError,
			frappe.ValidationError,
			frappe.DoesNotExistError,
			KeyError,
			ValueError,
		) as e:
			frappe.db.rollback()
			return _reply(
				{
					"jsonrpc": "2.0",
					"id": mid,
					"result": {"isError": True, "content": [{"type": "text", "text": str(e)}]},
				}
			)
		text = json.dumps(result, ensure_ascii=False, default=str)
		if cache_key:
			frappe.db.commit()  # the tool's write is kept before its answer is remembered
			frappe.cache().set_value(cache_key, text, expires_in_sec=24 * 3600)
		return _reply({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}]}})
	return _reply({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found"}})
