"""Hadir Chat on the ERPNext website (owner item 5, contract R9): the data one page needs, made on the server."""

import frappe

from . import pairing


@frappe.whitelist(allow_guest=True, methods=["GET"])  # nosemgrep: guest-whitelisted-method
def page_data(path: str = "/"):
	"""None while the chat is off, unpaired, or this page is left out. Never the identity secret: only the hash for the
	signed-in user, and nothing personal for a visitor."""
	path = path if isinstance(path, str) and path.startswith("/") else "/"
	lang = frappe.local.lang or "en"
	return pairing.widget_page_data(path[:200], lang, frappe.session.user)
