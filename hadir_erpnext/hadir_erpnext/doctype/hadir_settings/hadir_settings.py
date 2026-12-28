import frappe
from frappe import _
from frappe.model.document import Document

from hadir_erpnext.hadir_client import HadirClient, HadirError


class HadirSettings(Document):
    pass


@frappe.whitelist()
def test_connection():
    frappe.only_for("System Manager")
    s = frappe.get_single("Hadir Settings")
    try:
        answer = HadirClient(s.get_password("api_key", raise_exception=False), s.get_password("signing_secret", raise_exception=False), s.base_url).ping()
    except HadirError as e:
        frappe.throw(_("Hadir Chat refused the connection: {0}").format(e))
    return (answer.get("account") or {}).get("name") or ""
