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


def currency_digits(currency):
	"""This site's decimals for a currency (Currency.fraction_units: 100 → 2, 1000 → 3, 1 → 0), said beside every amount it
	gives, so Hadir reads amount_minor with the same decimals (owner, 2026-12-31)."""
	units = frappe.get_cached_value("Currency", currency, "fraction_units") if currency else None
	try:
		units = int(units or 0)
	except (TypeError, ValueError):
		units = 0
	return max(0, len(str(units)) - 1) if units and str(units).strip("0") == "1" else 2


def _m(amount, currency, digits=None):
	"""Integer minor units + ISO currency + the decimals used, as the contract says."""
	d = currency_digits(currency) if digits is None else digits
	return {"amount_minor": round(flt(amount) * 10**d), "currency": currency, "currency_digits": d}


def _user_from_token():
	token = frappe.get_request_header("X-Hadir-Frappe-Token") or ""
	if ":" not in token:
		return None
	key, secret = token.split(":", 1)
	user = frappe.db.get_value("User", {"api_key": key, "enabled": 1}, "name")
	if not user:
		return None
	return user if secret_matches(user, secret) else None


def secret_matches(user, secret):
	"""Whether `secret` is the user's API secret. Frappe 15.133+ and 16 keep it as a hash, checked with
	check_api_secret; older Frappe kept it encrypted. A site upgraded since keeps old secrets encrypted
	until its keys are made again, so both are tried."""
	if not secret:
		return False
	try:
		from frappe.utils.password import check_api_secret
	except ImportError:
		check_api_secret = None
	if check_api_secret and check_api_secret(user, secret):
		return True
	stored = get_decrypted_password("User", user, "api_secret", raise_exception=False) or ""
	return bool(stored) and hmac.compare_digest(stored, secret)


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
	# The customer's own phone and e-mail: Hadir hides a customer marked secret by them, in a summary as in a
	# search (owner, 2027-01-02).
	contact = frappe.db.get_value("Customer", c, ["mobile_no", "email_id"], as_dict=True) or {}
	return {
		"customer": c,
		"mobile_no": contact.get("mobile_no") or None,
		"email_id": contact.get("email_id") or None,
		"outstanding": _m(own["outstanding"], currency),
		"overdue": _m(own["overdue"], currency),
		"by_currency": [
			{"outstanding": _m(v["outstanding"], cur), "overdue": _m(v["overdue"], cur)}
			for cur, v in sorted(totals.items())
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
	_note("Quotation", q.name, a)
	return {"name": q.name, "total": _m(q.grand_total, q.currency)}


def submit_sales_order(a):
	so = frappe.get_doc("Sales Order", a["sales_order"])
	so.submit()
	_note("Sales Order", so.name, a)
	return {"name": so.name, "status": so.status}


def cancel_sales_order(a):
	so = frappe.get_doc("Sales Order", a["sales_order"])
	so.cancel()
	_note("Sales Order", so.name, a)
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
	_note("Lead", lead.name, a)
	return {"name": lead.name}


def add_comment(a):
	doc = frappe.get_doc(a["doctype"], a["name"])
	doc.check_permission("read")
	# The employee's name with the comment itself (one comment, not two).
	content = str(a["content"]) + (f"\n\n{str(a['note'])[:500]}" if a.get("note") else "")
	c = doc.add_comment("Comment", content)
	return {"name": c.name}


class ToolRefused(Exception):
	"""A staff tool that cannot run here, answered as a tool error with a stable code."""

	def __init__(self, code, message):
		super().__init__(message)
		self.code = code


def _from_minor(amount_minor, digits):
	return flt(amount_minor) / 10**digits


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
	"""Staff (confirmed in Hadir): a customer's payment on an invoice, through the same locked code as the automation
	user's api.register_payment (hadir_erpnext.money)."""
	from . import money

	try:
		out = money.record_payment(
			a["invoice"],
			a["amount_minor"],
			currency=a.get("currency"),
			currency_digits=a.get("currency_digits"),
			payment_date=a.get("payment_date"),
			external_ref=a.get("external_ref"),
			allow_partial=a.get("allow_partial") is not False,
			mode_of_payment=a.get("mode_of_payment"),
			reference_no=a.get("reference_no"),
			reference_date=a.get("reference_date"),
		)
	except money.Refused as e:
		frappe.db.rollback()
		raise ToolRefused(e.code, e.message) from None
	if not out["duplicate"]:
		_note("Payment Entry", out["payment_id"], a)
	return {
		**out,
		"payment_entry": out["payment_id"],
		"amount": _m(
			_from_minor(out["amount_minor"], out["currency_digits"]), out["currency"], out["currency_digits"]
		),
	}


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
				"note": S,
				"items": {"type": "array", "items": _s({"item_code": S, "qty": N}, ["item_code"])},
			},
			["customer", "items"],
		),
	),
	"erpnext.submit_sales_order": (
		submit_sales_order,
		"write",
		"Submit a sales order",
		_s({"sales_order": S, "note": S}, ["sales_order"]),
	),
	"erpnext.cancel_sales_order": (
		cancel_sales_order,
		"write",
		"Cancel a sales order",
		_s({"sales_order": S, "note": S}, ["sales_order"]),
	),
	"erpnext.create_lead": (
		create_lead,
		"write",
		"Create a lead",
		_s({"lead_name": S, "mobile_no": S, "email_id": S, "note": S}, ["lead_name"]),
	),
	"erpnext.hold_stock": (
		hold_stock,
		"write",
		"Staff (confirmed in Hadir): reserve stock for a sales order",
		_s(
			{"item_code": S, "qty": N, "warehouse": S, "sales_order": S, "idempotency_key": S, "note": S},
			["item_code", "qty", "idempotency_key"],
		),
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
			{
				"invoice": S,
				"amount_minor": I,
				"currency": S,
				"currency_digits": I,
				"mode_of_payment": S,
				"reference_no": S,
				"reference_date": S,
				"payment_date": S,
				"external_ref": S,
				"allow_partial": {"type": "boolean"},
				"idempotency_key": S,
				"note": S,
			},
			["invoice", "amount_minor", "currency", "currency_digits", "idempotency_key"],
		),
	),
	"erpnext.create_customer": (
		create_customer,
		"write",
		"Staff (confirmed in Hadir): create a customer",
		_s(
			{
				"customer_name": S,
				"customer_type": S,
				"mobile_no": S,
				"email_id": S,
				"idempotency_key": S,
				"note": S,
			},
			["customer_name", "idempotency_key"],
		),
	),
	"erpnext.add_comment": (
		add_comment,
		"write",
		"Add a comment to a document",
		_s({"doctype": S, "name": S, "content": S, "note": S}, ["doctype", "name", "content"]),
	),
}


STAFF_TOOLS = {
	"erpnext.hold_stock",
	"erpnext.confirm_delivery",
	"erpnext.record_payment",
	"erpnext.create_customer",
}


def _reply(payload, status=200):
	# A raw JSON-RPC body, not Frappe's {"message": …} wrapper: MCP clients read it as is.
	from werkzeug.wrappers import Response

	return Response(
		json.dumps(payload, ensure_ascii=False, default=str), status=status, content_type="application/json"
	)


# The reserved, not yet answered, value of a staff tool's idempotency key.
PENDING = "__hadir_pending__"


def _reserve(cache_key):
	"""Reserve a staff tool's idempotency key BEFORE the tool runs (owner, 2026-12-31): two identical actions at the same
	moment record once. None: reserved, run the tool. Otherwise the answer to give instead: the first call's answer, or
	{"error": "in_progress"} while it is still running. An atomic SET NX in Redis; a reservation a crash left behind
	expires after ten minutes."""
	cache = frappe.cache()
	key = cache.make_key(cache_key)
	# nosemgrep: frappe-cache-breaks-multitenancy -- make_key adds the site's prefix; set_value has no NX
	if cache.set(key, PENDING.encode(), nx=True, ex=600):
		return None
	value = cache.get(key)
	value = value.decode() if isinstance(value, bytes) else value
	if not value or value == PENDING:
		return json.dumps({"error": "in_progress"})
	return value


def _release(cache_key):
	"""A refused or failed action gives its reservation back, so the same key may be tried again."""
	if cache_key:
		frappe.cache().delete(frappe.cache().make_key(cache_key))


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
				return _reply(
					{
						"jsonrpc": "2.0",
						"id": mid,
						"result": {
							"isError": True,
							"content": [
								{
									"type": "text",
									"text": json.dumps(
										{
											"error": "idempotency_key_required",
											"message": "idempotency_key is required",
										}
									),
								}
							],
						},
					}
				)
			cache_key = (
				f"hadir_tool:{frappe.session.user}:{params.get('name')}:{args['idempotency_key'][:64]}"
			)
			done = _reserve(cache_key)
			if done is not None:
				return _reply(
					{
						"jsonrpc": "2.0",
						"id": mid,
						"result": {
							"isError": done.startswith('{"error"'),
							"content": [{"type": "text", "text": done}],
						},
					}
				)
		try:
			result = tool[0](args)
		except ToolRefused as e:
			frappe.db.rollback()
			_release(cache_key)
			return _reply(
				{
					"jsonrpc": "2.0",
					"id": mid,
					"result": {
						"isError": True,
						"content": [
							{"type": "text", "text": json.dumps({"error": e.code, "message": str(e)})}
						],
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
			_release(cache_key)
			return _reply(
				{
					"jsonrpc": "2.0",
					"id": mid,
					"result": {"isError": True, "content": [{"type": "text", "text": str(e)}]},
				}
			)
		text = json.dumps(result, ensure_ascii=False, default=str)
		if cache_key:
			frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the tool's write is kept before its answer is remembered
			# nosemgrep: frappe-cache-breaks-multitenancy -- the key goes through make_key (the site's prefix); the raw call pairs with _reserve's SET NX
			frappe.cache().set(frappe.cache().make_key(cache_key), text.encode(), ex=24 * 3600)
		return _reply({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}]}})
	return _reply({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found"}})
