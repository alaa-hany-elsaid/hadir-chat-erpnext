"""Event hints added by the module freeze (2026-12-30, Sessions 2 and 4): same envelope as pairing.hint, sent after
commit, best effort. The engine re-reads every record, so a hint only has to arrive."""

import frappe

from hadir_erpnext.pairing import is_paired


def _send(events):
	events = [e for e in events if e.get("name")]
	if not events or not is_paired():
		return
	now = str(frappe.utils.now_datetime())
	for e in events:
		e.setdefault("modified", now)
	frappe.enqueue(
		"hadir_erpnext.pairing.send_hints", queue="short", enqueue_after_commit=True, events=events
	)


def _row(doc, event, **extra):
	return {
		"doctype": doc.doctype,
		"name": doc.name,
		"event": event,
		"modified": str(doc.modified),
		"company": doc.get("company") or None,
		**extra,
	}


def _changed(doc, *fields):
	return any(doc.has_value_changed(f) for f in fields)


def sales_invoice_after_submit(doc, method=None):
	"""H1 / S4-H4: a submitted invoice's status or outstanding amount, or its due date / payment schedule, changed."""
	events = []
	if _changed(doc, "status", "outstanding_amount"):
		events.append(
			_row(doc, "payment_state changed", **({"is_return": 1} if doc.get("is_return") else {}))
		)
	if _changed(doc, "due_date", "payment_schedule", "payment_terms_template"):
		events.append(_row(doc, "due changed"))
	_send(events)


def sales_invoice_orders(doc, method=None):
	"""H10: the Sales Orders an invoice bills (per_billed is written with db_set, without an event of its own)."""
	orders = sorted({item.sales_order for item in doc.get("items") or [] if item.get("sales_order")})
	_send(
		[
			{
				"doctype": "Sales Order",
				"name": so,
				"event": "invoice_status changed",
				"company": doc.get("company") or None,
			}
			for so in orders
		]
	)


def payment_entry_after_submit(doc, method=None):
	"""H2 / S4-H2: a submitted Payment Entry changed (what Frappe allows after submit)."""
	_send([_row(doc, "updated")])


def payment_entry_submitted(doc, method=None):
	"""H2: an amended Payment Entry (a new document replacing a cancelled one)."""
	if doc.get("amended_from"):
		_send([_row(doc, "amended", amended_from=doc.amended_from)])


def payment_ledger_entry(doc, method=None):
	"""S4-H3: every settlement against a customer's invoice (payment, journal entry, reconciliation, credit note) writes a
	Payment Ledger Entry; Sales Invoice.outstanding_amount itself changes with db_set and sends nothing."""
	if doc.get("party_type") != "Customer" or doc.get("against_voucher_type") != "Sales Invoice":
		return
	_send(
		[
			{
				"doctype": "Sales Invoice",
				"name": doc.against_voucher_no,
				"event": "balance changed",
				"company": doc.get("company") or None,
			}
		]
	)


def journal_entry(doc, method=None):
	"""S4-H6: a Journal Entry submitted or cancelled with customer rows, with the customers named."""
	parties = sorted(
		{
			row.party
			for row in doc.get("accounts") or []
			if row.get("party_type") == "Customer" and row.get("party")
		}
	)
	if parties:
		_send([_row(doc, "submitted" if method == "on_submit" else "cancelled", parties=parties)])


def delivery_note_after_submit(doc, method=None):
	"""H5: the transporter or the LR / tracking number of a submitted Delivery Note changed."""
	if _changed(doc, "lr_no", "transporter", "lr_date"):
		_send([_row(doc, "tracking changed")])


def shipment(doc, method=None):
	"""H5: a Shipment submitted, or its AWB number changed after submit."""
	if method == "on_submit" or _changed(doc, "awb_number", "carrier", "tracking_url"):
		orders = sorted(
			{row.delivery_note for row in doc.get("shipment_delivery_note") or [] if row.get("delivery_note")}
		)
		_send([_row(doc, "tracking changed", delivery_notes=orders)])


def sales_order_after_submit(doc, method=None):
	"""H6: the shipping address of a submitted Sales Order changed."""
	if _changed(doc, "shipping_address_name", "shipping_address"):
		_send([_row(doc, "address changed")])


def coupon_code(doc, method=None):
	"""H7: a coupon used (its use count changed)."""
	if method == "after_insert" or _changed(doc, "used"):
		_send([_row(doc, "created" if method == "after_insert" else "used")])


def pos_closing_entry(doc, method=None):
	"""H8: the day's till closed."""
	_send([_row(doc, "closed", pos_profile=doc.get("pos_profile"))])


def pos_merge_log(doc, method=None):
	"""H9: POS Invoices consolidated into a Sales Invoice; the engine counts each sale once, never the merged invoice."""
	names = [row.pos_invoice for row in doc.get("pos_invoices") or [] if row.get("pos_invoice")]
	_send(
		[
			{
				"doctype": "POS Invoice",
				"name": n,
				"event": "invoiced",
				"company": doc.get("company") or None,
				"consolidated_invoice": doc.get("consolidated_invoice"),
			}
			for n in names
		]
	)
