import frappe
from frappe import _
from frappe.model.document import Document

from hadir_erpnext.hadir_client import HadirClient, HadirError


class HadirSettings(Document):
	def validate(self):
		# An administrator who flips the website chat by hand decides from then on: Hadir's recommended button
		# (widget_recommended) never changes it again.
		if self.has_value_changed("widget_enabled") and not self.is_new():
			self.widget_set_by_hand = 1
			self.widget_note = None


@frappe.whitelist()
def test_connection():
	frappe.only_for("System Manager")
	s = frappe.get_single("Hadir Settings")
	try:
		answer = HadirClient(
			s.get_password("api_key", raise_exception=False),
			s.get_password("signing_secret", raise_exception=False),
			s.base_url,
		).ping()
	except HadirError as e:
		frappe.throw(_("Hadir Chat refused the connection: {0}").format(str(e)))
	return (answer.get("account") or {}).get("name") or ""
