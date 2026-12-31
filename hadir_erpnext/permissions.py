"""Permission hooks (module freeze 2026-12-30)."""

import frappe

HADIR_PREFIX = "HADIR-"


def payment_entry(doc, ptype=None, user=None, debug=False):
	"""payment_cancel_own: «Hadir Automation» may cancel only the Payment Entries Hadir made (reference HADIR-…).
	Every other user and every other permission type is left to Frappe: True, which a controller hook uses for «no
	objection» (it can only deny). Frappe 16 reads None as a denial, so returning None refused every Payment Entry on 16,
	for staff too (found in the final round)."""
	from hadir_erpnext.pairing import is_bot

	if ptype != "cancel" or not is_bot(user or frappe.session.user):
		return True
	ref = (doc.get("reference_no") or "") if hasattr(doc, "get") else ""
	return True if ref.startswith(HADIR_PREFIX) else False
