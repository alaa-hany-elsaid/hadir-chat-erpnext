app_name = "hadir_erpnext"
app_title = "Hadir Chat – Omnichannel Inbox & AI Sales for ERPNext"  # noqa: RUF001 -- the owner's product name has an en dash
app_publisher = "Hadir Chat"
app_description = "حاضر شات: كل قنواتك في صندوق واحد، من واتساب وإنستغرام وماسنجر وتليجرام لمحادثة الموقع، ومعاها حاضر AI بيرد ويبيع ويحصّل من داخل ERPNext"
app_email = "support@hadir.chat"
app_license = "mit"
required_apps = ["erpnext"]

# «WhatsApp» on the customer, the quotation, the sales order and the invoice.
doctype_js = {
	"Customer": ["public/js/hadir_whatsapp.js", "public/js/hadir_conversations.js"],
	"Quotation": [
		"public/js/hadir_whatsapp.js",
		"public/js/hadir_conversations.js",
		"public/js/hadir_links.js",
	],
	"Sales Order": ["public/js/hadir_whatsapp.js", "public/js/hadir_conversations.js"],
	"Sales Invoice": [
		"public/js/hadir_whatsapp.js",
		"public/js/hadir_conversations.js",
		"public/js/hadir_links.js",
	],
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
		"filters": [
			[
				"name",
				"in",
				[
					"Sales Order-hadir_payment_method",
					"User-hadir_link_state",
					"User-hadir_pending_admin",
					"Payment Entry-hadir_external_ref",
				],
			]
		],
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
	"Sales Order": {
		**_events,
		"before_save": "hadir_erpnext.api.set_payment_method",
		"on_update_after_submit": "hadir_erpnext.hints.sales_order_after_submit",
	},
	"Delivery Note": {**_events, "on_update_after_submit": "hadir_erpnext.hints.delivery_note_after_submit"},
	"Sales Invoice": {
		**_events,
		"on_submit": [_hint, "hadir_erpnext.hints.sales_invoice_orders"],
		"on_cancel": [_hint, "hadir_erpnext.hints.sales_invoice_orders"],
		"on_update_after_submit": "hadir_erpnext.hints.sales_invoice_after_submit",
	},
	"Payment Entry": {
		**_events,
		"on_submit": [_hint, "hadir_erpnext.hints.payment_entry_submitted"],
		"on_update_after_submit": "hadir_erpnext.hints.payment_entry_after_submit",
	},
	"Quotation": _events,
	"POS Invoice": _events,
	"Lead": {"after_insert": _hint, "on_update": _hint},
	"Opportunity": {"after_insert": _hint, "on_update": _hint},
	# Phones and emails live on Contact and Address too: their changes are hints for the customer.
	# What «حاضر AI» learns by itself (hadir_erpnext.facts).
	"Company": {"on_update": "hadir_erpnext.facts.company_changed"},
	"Web Page": {
		"on_update": "hadir_erpnext.facts.page_changed",
		"on_trash": "hadir_erpnext.facts.page_deleted",
	},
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
	# Module freeze (2026-12-30): settlements, journal entries, shipments, coupons and the till.
	"Payment Ledger Entry": {"after_insert": "hadir_erpnext.hints.payment_ledger_entry"},
	"Journal Entry": {
		"on_submit": "hadir_erpnext.hints.journal_entry",
		"on_cancel": "hadir_erpnext.hints.journal_entry",
	},
	"Shipment": {
		"on_submit": "hadir_erpnext.hints.shipment",
		"on_update_after_submit": "hadir_erpnext.hints.shipment",
	},
	"Coupon Code": {
		"after_insert": "hadir_erpnext.hints.coupon_code",
		"on_update": "hadir_erpnext.hints.coupon_code",
	},
	"POS Closing Entry": {"on_submit": "hadir_erpnext.hints.pos_closing_entry"},
	"POS Invoice Merge Log": {"on_submit": "hadir_erpnext.hints.pos_merge_log"},
	"User": {
		"after_insert": _hint,
		"on_update": _hint,
		"after_rename": "hadir_erpnext.pairing.hint_user_renamed",
	},
}

scheduler_events = {
	"cron": {"*/15 * * * *": ["hadir_erpnext.pairing.heartbeat", "hadir_erpnext.facts.push_learning"]}
}

after_install = "hadir_erpnext.pairing.after_install"
after_migrate = "hadir_erpnext.pairing.after_install"
before_uninstall = "hadir_erpnext.pairing.before_uninstall"

# payment_cancel_own (module freeze 2026-12-30): Hadir's automation user may cancel only its own Payment Entries.
has_permission = {"Payment Entry": "hadir_erpnext.permissions.payment_entry"}
