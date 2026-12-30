"""Permission hooks (module freeze 2026-12-30)."""

import frappe

HADIR_PREFIX = "HADIR-"


def payment_entry(doc, ptype=None, user=None, debug=False):
	"""payment_cancel_own: «Hadir Automation» may cancel only the Payment Entries Hadir made (reference HADIR-…).
	Every other user and every other permission type is left to Frappe (None)."""
	from hadir_erpnext.pairing import BOT_USER

	if ptype != "cancel" or (user or frappe.session.user) != BOT_USER:
		return None
	ref = (doc.get("reference_no") or "") if hasattr(doc, "get") else ""
	return True if ref.startswith(HADIR_PREFIX) else False
