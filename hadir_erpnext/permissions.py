"""Permission hooks (module freeze 2026-12-30)."""

import frappe

HADIR_PREFIX = "HADIR-"


def _no_objection():
	"""What a has_permission hook answers when it does not refuse. It may only narrow, never grant (owner, 2026-12-31):
	- Frappe 15 returns the FIRST answer that is not None, so True would end the check and override another app's
	  refusal: there «no objection» is None;
	- Frappe 16 reads None as a refusal (it refused every Payment Entry, final round): there it is True, and the
	  other apps' hooks are still asked."""
	try:
		major = int(str(frappe.__version__).split(".")[0])
	except (TypeError, ValueError):
		major = 15
	return True if major >= 16 else None


def payment_entry(doc, ptype=None, user=None, debug=False):
	"""payment_cancel_own: «Hadir Automation» may cancel only the Payment Entries Hadir made (reference HADIR-…): that is
	the only thing this hook refuses. Everything else is left to Frappe and the other apps (no objection)."""
	from hadir_erpnext.pairing import is_bot

	if ptype != "cancel" or not is_bot(user or frappe.session.user):
		return _no_objection()
	ref = (doc.get("reference_no") or "") if hasattr(doc, "get") else ""
	return _no_objection() if ref.startswith(HADIR_PREFIX) else False
