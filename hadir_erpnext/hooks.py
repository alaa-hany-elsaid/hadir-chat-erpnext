app_name = "hadir_erpnext"
app_title = "Hadir Chat"
app_publisher = "Hadir Chat"
app_description = "WhatsApp and customer conversations from Hadir Chat, inside ERPNext"
app_email = "support@hadir.chat"
app_license = "mit"
required_apps = ["erpnext"]

# «WhatsApp» on the customer, the quotation, the sales order and the invoice.
doctype_js = {
	"Customer": ["public/js/hadir_whatsapp.js", "public/js/hadir_conversations.js"],
	"Quotation": ["public/js/hadir_whatsapp.js", "public/js/hadir_conversations.js", "public/js/hadir_links.js"],
	"Sales Order": ["public/js/hadir_whatsapp.js", "public/js/hadir_conversations.js"],
	"Sales Invoice": ["public/js/hadir_whatsapp.js", "public/js/hadir_conversations.js", "public/js/hadir_links.js"],
	"POS Invoice": "public/js/hadir_whatsapp.js",
	"Lead": "public/js/hadir_whatsapp.js",
	"Payment Entry": "public/js/hadir_whatsapp.js",
	"Delivery Note": "public/js/hadir_whatsapp.js",
}

# Hadir Chat on the website pages, only when an administrator turned it on (it asks the server first).
web_include_js = ["/assets/hadir_erpnext/js/hadir_widget.js"]
app_include_css = ["/assets/hadir_erpnext/css/hadir_erpnext.css"]
app_include_js = ["/assets/hadir_erpnext/js/hadir_time.js"]

# The Sales Order payment field and the employee's opt-in. The two roles and the read-only
# permissions are added at install with Frappe's add_permission (pairing.setup_roles), never as a
# fixture of custom permissions, which would replace every standard role's permissions.
fixtures = [
	{
		"dt": "Custom Field",
		"filters": [["name", "in", ["Sales Order-hadir_payment_method", "User-hadir_link_state", "User-hadir_pending_admin"]]],
	},
]

_hint = "hadir_erpnext.pairing.hint"
_events = {
	"after_insert": _hint,
	"on_update": _hint,
	"on_submit": _hint,
	"on_cancel": _hint,
	"on_trash": _hint,
}
doc_events = {
	# New and changed customers become Hadir Chat contacts (when switched on); hints for the engine.
	"Customer": {
		"after_insert": ["hadir_erpnext.pairing.queue_customer", _hint],
		"on_update": ["hadir_erpnext.pairing.queue_customer", _hint],
		"on_trash": _hint,
	},
	"Sales Order": {**_events, "before_save": "hadir_erpnext.api.set_payment_method"},
	"Delivery Note": _events,
	"Sales Invoice": _events,
	"Payment Entry": _events,
	"Quotation": _events,
	"POS Invoice": _events,
	"Lead": {"after_insert": _hint, "on_update": _hint},
	"Opportunity": {"after_insert": _hint, "on_update": _hint},
	# Phones and emails live on Contact and Address too: their changes are hints for the customer.
	"Contact": {
		"after_insert": [_hint, "hadir_erpnext.pairing.queue_linked_customers"],
		"on_update": [_hint, "hadir_erpnext.pairing.queue_linked_customers"],
		"on_trash": _hint,
	},
	"Address": {
		"after_insert": [_hint, "hadir_erpnext.pairing.queue_linked_customers"],
		"on_update": [_hint, "hadir_erpnext.pairing.queue_linked_customers"],
	},
	# Bin quantities change through db_set (no on_update): every stock ledger entry hints its Bin.
	"Stock Ledger Entry": {"after_insert": "hadir_erpnext.pairing.hint_bin"},
	"User": {
		"after_insert": _hint,
		"on_update": _hint,
		"after_rename": "hadir_erpnext.pairing.hint_user_renamed",
	},
}

scheduler_events = {"cron": {"*/15 * * * *": ["hadir_erpnext.pairing.heartbeat"]}}

after_install = "hadir_erpnext.pairing.after_install"
after_migrate = "hadir_erpnext.pairing.after_install"
before_uninstall = "hadir_erpnext.pairing.before_uninstall"
