import frappe


def execute():
	"""0.3.0 (contract v4.1): no per-employee keys. Revoke the employee keys the app minted and remove the
	«Use Hadir Chat with my ERPNext access» field; the company keys (ai, automation) stay."""
	from hadir_erpnext.pairing import revoke_employee_keys

	if frappe.db.exists("DocType", "Hadir Member Key"):
		revoke_employee_keys()
	if frappe.db.exists("Custom Field", "User-hadir_key_opt_in"):
		frappe.delete_doc("Custom Field", "User-hadir_key_opt_in", ignore_permissions=True, force=True)
	if frappe.db.has_column("User", "hadir_link_state"):
		frappe.db.sql(
			"update `tabUser` set hadir_link_state = null where hadir_link_state not in ('mapped', 'unmapped')"
		)
