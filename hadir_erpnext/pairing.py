"""Pairing with Hadir Chat and everything after it.

State lives in the «Hadir Settings» single doctype (the secret as a Password field).

Security: Hadir only at its own https address (or the test address in
site_config.json, `hadir_chat_engine_url`); the read-only role is added with Frappe's own
add_permission so standard roles keep their access; an employee key only after the employee opts
in, never replacing a key the app did not make, and revoked on disconnect.
"""

import json
import time

import frappe
from frappe import _
from frappe.utils import add_days, get_url, now_datetime

from .hadir_client import HINT_TIMEOUT, HadirError, PairedClient, hadir_base, pair

AI_ROLE = "Hadir AI Read"
SEND_ROLE = "Hadir Send WhatsApp"
AUTOMATION_ROLE = "Hadir Automation"
# Exactly what the engine does with the automation credential (contract v2, R3): no delete anywhere.
# Staff-initiated writes use the employee's own key; this user is the fallback and the engine's background work.
AUTOMATION_PERMS = {
	"Sales Order": ("read",),
	"Delivery Note": ("read",),
	"Quotation": ("read",),
	"Customer": ("read", "create"),
	"Contact": ("read",),
	"Address": ("read",),
	"Lead": ("read",),
	"Comment": ("create",),
	"Payment Entry": ("read",),
	"Sales Invoice": ("read",),
	"Company": ("read",),
	"Global Defaults": ("read",),
	"System Settings": ("read",),
	"Item": ("read",),
	"Item Price": ("read",),
	"Bin": ("read",),
	"Pricing Rule": ("read",),
	"Coupon Code": ("read",),
	"Mode of Payment": ("read",),
	"Account": ("read",),
	"Price List": ("read",),
	"POS Invoice": ("read",),
	# Reads, always (module freeze 2026-12-30: tracking_read, accounting_read, Session 4's reads).
	"Shipment": ("read",),
	"Shipment Parcel": ("read",),
	"Payment Ledger Entry": ("read",),
	"GL Entry": ("read",),
	"Journal Entry": ("read",),
	"Opportunity": ("read",),
	"Payment Terms Template": ("read",),
	"Customer Group": ("read",),
	"Territory": ("read",),
	"Sales Person": ("read",),
	"Bank Account": ("read",),
	"Fiscal Year": ("read",),
	"Currency Exchange": ("read",),
	"Loyalty Point Entry": ("read",),
	"Dunning": ("read",),
	"Currency": ("read",),
}
# Contract v4 §E9: granted only while the feature that needs them is on (Hadir's heartbeat `rights` / settings_changed).
AUTOMATION_FEATURE_PERMS = {
	"accept_links": {"Sales Order": ("create", "write", "submit")},
	"invoice_on_order_confirm": {"Sales Invoice": ("create", "write", "submit")},
	"payment_links": {"Payment Entry": ("create", "write", "submit")},
	"coupons": {"Coupon Code": ("create",)},
	# Module freeze (2026-12-30): one entry per right the heartbeat lists; never delete.
	"order_mark_paid": {
		"Payment Entry": ("create", "write", "submit"),
		"Sales Invoice": ("create", "write", "submit"),
	},
	"cod_answer": {"Sales Order": ("write", "submit", "cancel")},
	"payment_record": {"Payment Entry": ("create", "write", "submit")},
	"bank_payments": {"Payment Entry": ("create", "write", "submit")},
	# payment_cancel_own: no cancel right on Payment Entry at all; api.cancel_payment cancels Hadir's own entry only.
	"coupon_create": {"Pricing Rule": ("create",), "Coupon Code": ("create",)},
	"order_address_edit": {"Address": ("create", "write")},
	"pos_read": {"POS Closing Entry": ("read",), "POS Profile": ("read",)},
	"reminder_note": {"Comment": ("create",)},
	# v4.1 §2: while erp_write is on for anyone, the staff write tools run on this user.
	"erp_write": {
		"Payment Entry": ("create", "write", "submit"),
		"Delivery Note": ("create", "write", "submit"),
		"Stock Reservation Entry": ("read", "create", "submit"),
		# Owner, 2027-01-02: «مساعد حاضر» also makes quotations and leads, and submits and cancels sales orders.
		"Sales Order": ("write", "submit", "cancel"),
		"Quotation": ("create", "write"),
		"Lead": ("create", "write"),
		"Customer": ("create",),
	},
}
AI_DOCTYPES = [
	"Item",
	"Website Item",
	"Item Price",
	"Bin",
	"Sales Order",
	"Delivery Note",
	"Sales Invoice",
	"Quotation",
	"Customer",
	"Contact",
	"Currency",
	"Company",
	# Session 4 (module freeze 2026-12-30): the customer's own payments and terms.
	"Payment Entry",
	"Payment Ledger Entry",
	"Payment Terms Template",
]
RETRY_KEY = "hadir_contact_retry"
ROTATE_DAYS = 90
MEMBERS_PER_CALL = 500
EVENTS_PER_CALL = 100
# The app's two technical users. Frappe 16 refuses a reserved domain such as .invalid as an email address (and the
# user's name is its email), so new sites get an address on Hadir's own domain that receives no mail. A site paired
# before keeps its user under the old name: renaming it would break its keys and links.
AI_USER = "hadir.ai@users.noreply.hadir.chat"
BOT_USER = "hadir.bot@users.noreply.hadir.chat"
LEGACY_AI_USER = "hadir.ai@hadir.invalid"
LEGACY_BOT_USER = "hadir.bot@hadir.invalid"
AI_USERS = (AI_USER, LEGACY_AI_USER)
BOT_USERS = (BOT_USER, LEGACY_BOT_USER)
SKIP_USERS = {"Administrator", "Guest", *AI_USERS, *BOT_USERS}


def _user_name(new, legacy):
	"""The technical user's name on this site: the one it already has, else the new address."""
	return legacy if frappe.db.exists("User", legacy) else new


def ai_user_name():
	return _user_name(AI_USER, LEGACY_AI_USER)


def bot_user_name():
	return _user_name(BOT_USER, LEGACY_BOT_USER)


def is_bot(user):
	return user in BOT_USERS


EVENT_DOCTYPES = [
	"Sales Order",
	"Delivery Note",
	"Sales Invoice",
	"Payment Entry",
	"Quotation",
	"Customer",
	"User",
	"POS Invoice",
	"Lead",
	"Opportunity",
	"Contact",
	"Address",
	"Bin",
]


def settings():
	return frappe.get_single("Hadir Settings")


def is_paired():
	s = settings()
	return bool(s.pairing_id and s.get_password("pairing_secret", raise_exception=False))


def engine_url():
	return hadir_base(None, frappe.conf.get("hadir_chat_engine_url"))


def api_base():
	return hadir_base(None, frappe.conf.get("hadir_chat_engine_url"), "/api/v1/hadir")


def client():
	s = settings()
	return PairedClient(engine_url(), s.pairing_id, s.get_password("pairing_secret", raise_exception=False))


# ---------------------------------------------------------------- install
def setup_roles():
	"""after_install / after_migrate: the two roles, and read on the listed doctypes for «Hadir AI Read»
	with Frappe's own add_permission, which first copies a doctype's standard permissions, so every
	other role keeps exactly what it had."""
	from frappe.permissions import add_permission

	for role in (AI_ROLE, SEND_ROLE, AUTOMATION_ROLE):
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
				ignore_permissions=True
			)
	for doctype in AI_DOCTYPES:
		if frappe.db.exists("DocType", doctype) and not frappe.db.exists(
			"Custom DocPerm", {"parent": doctype, "role": AI_ROLE, "permlevel": 0}
		):
			add_permission(doctype, AI_ROLE, 0)  # read only (its default ptype)
	_setup_automation_role()


def _automation_perms(rights=None):
	"""The base rights plus those of each feature Hadir says is on (v4 §E9)."""
	if rights is None:
		rights = engine_setting("rights", []) or []
	perms = {d: set(p) for d, p in AUTOMATION_PERMS.items()}
	for feature in rights:
		for doctype, ptypes in AUTOMATION_FEATURE_PERMS.get(feature, {}).items():
			perms.setdefault(doctype, set()).update(ptypes)
	return perms


def apply_automation_rights(rights=None):
	"""Called at install, on settings_changed and from the heartbeat: the role holds exactly what is on."""
	_setup_automation_role(_automation_perms(rights))


def _setup_automation_role(perms=None):
	"""«Hadir Automation»: exactly `perms` (default: the base rights plus the features on), set with Frappe's
	own permission API (which copies each doctype's standard permissions first, so no other role changes)."""
	from frappe.permissions import add_permission, update_permission_property

	if perms is None:
		perms = _automation_perms()
	for doctype, ptypes in perms.items():
		if not frappe.db.exists("DocType", doctype):
			continue
		if not frappe.db.exists(
			"Custom DocPerm", {"parent": doctype, "role": AUTOMATION_ROLE, "permlevel": 0}
		):
			add_permission(doctype, AUTOMATION_ROLE, 0)
		for ptype in ("read", "write", "create", "submit", "cancel", "delete"):
			want = 1 if ptype in ptypes else 0
			if (
				frappe.db.get_value(
					"Custom DocPerm", {"parent": doctype, "role": AUTOMATION_ROLE, "permlevel": 0}, ptype
				)
				!= want
			):
				update_permission_property(doctype, AUTOMATION_ROLE, 0, ptype, want)


def after_install():
	setup_roles()
	heartbeat()


def _versions():
	from frappe.utils.change_log import get_versions

	return {app: info.get("version") for app, info in get_versions().items()}


def _app_version():
	from hadir_erpnext import __version__

	return __version__


# What this app can do (Session 4, module freeze 2026-12-30): the engine never asks an older app for it.
CAPABILITIES = ("payment_hints_v2", "due_hints", "bank_payments", "record_payment_v2")


def _features():
	"""What this site can do that the engine needs to know (M2): Point of Sale in use, the Shipment doctype present."""
	return {
		"pos": bool(frappe.db.exists("DocType", "POS Profile") and frappe.db.count("POS Profile")),
		"shipment": bool(frappe.db.exists("DocType", "Shipment")),
	}


def _site_identity():
	"""Which site this is (Session 2, 2026-12-30): its name, and a uuid made once and kept in Hadir Settings. Frappe has
	no uuid of its own; a restored copy keeps both, a new site gets new ones. Hadir refuses a heartbeat from another site
	than the paired one (409 system_changed)."""
	uuid = frappe.db.get_single_value("Hadir Settings", "site_uuid")
	if not uuid:
		uuid = frappe.generate_hash(length=32)
		frappe.db.set_single_value("Hadir Settings", "site_uuid", uuid)
	return {"site": frappe.local.site, "site_uuid": uuid}


def _time_zone():
	"""The site's time zone (System Settings), so Hadir reads every `modified` and date in it."""
	from frappe.utils import get_system_timezone

	return get_system_timezone()


def _companies():
	return [
		{"name": c.name, "currency": c.default_currency}
		for c in frappe.get_all("Company", fields=["name", "default_currency"], order_by="name")
	]


def _default_company():
	"""The site's default company (Global Defaults, else the first one), with its currency (contract A4)."""
	name = frappe.defaults.get_global_default("company") or frappe.db.get_value(
		"Company", {}, "name", order_by="name"
	)
	if not name:
		return None
	return {"name": name, "currency": frappe.db.get_value("Company", name, "default_currency")}


def _mcp():
	return {"url": get_url("/api/method/hadir_erpnext.mcp.handle"), "protocol": "2025-06-18"}


# ---------------------------------------------------------------- technical users and keys
# The app's own users, remembered in Frappe's core defaults before an uninstall: the uninstall drops the app's tables
# with «Hadir Member Key», and a reinstall would otherwise refuse its own users as someone else's (Session 4,
# 2026-12-31: install, uninstall, install, pair refused).
OWN_USERS_DEFAULT = "hadir_erpnext_own_users"


def _own_users_from_before():
	try:
		return set(json.loads(frappe.db.get_default(OWN_USERS_DEFAULT) or "[]"))
	except ValueError:
		return set()


def _technical_user(email, first_name, roles, role_key):
	if frappe.db.exists("User", email):
		if (
			not frappe.db.exists("Hadir Member Key", {"user": email, "role": role_key})
			and email not in _own_users_from_before()
		):
			frappe.throw(
				_(
					"A user {0} already exists and was not made by this app. Remove it, then pair again."
				).format(email)
			)
		user = frappe.get_doc("User", email)
		user.enabled = 1
	else:
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": first_name,
				"user_type": "System User",
				"send_welcome_email": 0,
			}
		)
	user.set("roles", [])
	for role in roles:
		if frappe.db.exists("Role", role):
			user.append("roles", {"role": role})
	user.flags.ignore_permissions = True
	user.save()
	if not frappe.db.exists("Hadir Member Key", {"user": user.name, "role": role_key}):
		_record(user.name, role_key, "pending")  # marks the user as the app's own, by name
	return user.name


def _ai_user():
	return _technical_user(ai_user_name(), "حاضر AI", [AI_ROLE], "ai")


def _safe(e):
	"""What an error log may hold: the status and code only, never a message that could echo personal data."""
	if isinstance(e, HadirError):
		return f"HTTP {e.status} {e.code or ''}".strip()
	return type(e).__name__


def _commit_for_hadir():
	"""Commit before Hadir calls back into this site: Hadir signs in with the keys this request made,
	from its own request, which cannot see an open transaction. Never inside Frappe's test runner."""
	if not frappe.flags.in_test:
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- Hadir calls back with the keys just made


def _bot_user():
	return _technical_user(bot_user_name(), "Hadir Chat", [AUTOMATION_ROLE], "automation")


def _made_by_app(user):
	return bool(frappe.db.exists("Hadir Member Key", {"user": user, "made_by_app": 1}))


def _revoke(user):
	"""Really revoke a key this app made. Frappe keeps the secret in its own encrypted
	password table (__Auth), not in the User column, so it is removed there with Frappe's own API;
	the key name is cleared too, so the user has no key at all and a later opt-in makes a new one."""
	from frappe.utils.password import remove_encrypted_password

	if frappe.db.exists("User", user):
		remove_encrypted_password("User", user, "api_secret")
		frappe.db.set_value("User", user, {"api_key": None, "api_secret": None}, update_modified=False)


def _keys(user):
	"""A new key pair for `user`: Frappe keeps ONE secret per user, so the old one ends at once."""
	from frappe.core.doctype.user.user import generate_keys

	secret = generate_keys(user)["api_secret"]
	return frappe.db.get_value("User", user, "api_key"), secret


def _record(user, role, status):
	name = frappe.db.get_value("Hadir Member Key", {"user": user, "role": role})
	values = {
		"generated_on": now_datetime(),
		"next_rotation": add_days(now_datetime(), ROTATE_DAYS),
		"status": status,
		"made_by_app": 1,
	}
	if name:
		frappe.db.set_value("Hadir Member Key", name, values)
	else:
		frappe.get_doc({"doctype": "Hadir Member Key", "user": user, "role": role, **values}).insert(
			ignore_permissions=True
		)


def _due(user, role):
	nxt = frappe.db.get_value("Hadir Member Key", {"user": user, "role": role}, "next_rotation")
	return not nxt or nxt <= now_datetime()


# ---------------------------------------------------------------- pairing
def do_pair(code):
	frappe.only_for("System Manager")
	code = (code or "").strip().upper()
	if not code.startswith("HEP-"):
		frappe.throw(
			_(
				"Paste the pairing code from Hadir Chat («الإعدادات ← خيارات الربط ← ERPNext ← ربط تطبيق حاضر»)."
			)
		)
	s = settings()
	base = engine_url()
	ai, bot = _ai_user(), _bot_user()
	ai_key, ai_secret = _keys(ai)
	bot_key, bot_secret = _keys(bot)
	linked_site = get_url()
	payload = {
		"code": code,
		"base_url": linked_site,
		"versions": _versions(),
		"app_version": _app_version(),
		"module_version": _app_version(),
		"apps": frappe.get_installed_apps(),
		"companies": _companies(),
		"company": _default_company(),
		"time_zone": _time_zone(),
		**_site_identity(),
		"credentials": {
			"ai": {"user": ai, "api_key": ai_key, "api_secret": ai_secret},
			"automation": {"user": bot, "api_key": bot_key, "api_secret": bot_secret},
		},
		"mcp": _mcp(),
	}
	# The technical users and their keys are committed first: Hadir signs in with them before it answers.
	_commit_for_hadir()
	try:
		answer = pair(base, payload)
	except HadirError as e:
		_revoke(ai)
		_revoke(bot)
		_commit_for_hadir()
		messages = {
			"code_invalid": _("The code is unknown, expired or already used. Make a new one in Hadir Chat."),
			"not_available": _("ERPNext is not available on this Hadir Chat workspace yet."),
			"credentials_refused": _("Hadir Chat could not sign in with the keys this app made."),
		}
		frappe.throw(messages.get(e.code, _("Hadir Chat refused the pairing: {0}").format(str(e))))
	# Read again: while pairing, Hadir calls back into this site (settings, team) and saves these settings, so the copy
	# read before the call is stale; saving it would fail (TimestampMismatchError, found on ERPNext 16 with a real engine).
	s = settings()
	s.engine_url, s.pairing_id, s.events_url, s.paired, s.pairing_code = (
		base,
		answer.get("pairing_id"),
		answer.get("events_url"),
		1,
		None,
	)
	s.lost_reason = None
	s.pairing_secret = answer.get("secret")
	s.flags.ignore_permissions = True
	s.save()
	# The site address Hadir was linked with (contract v6.8's <site>): kept here, never read from a later request.
	frappe.db.set_default(LINKED_SITE_KEY, linked_site)
	_record(ai, "ai", "stored")
	_record(bot, "automation", "stored")
	# The pairing is kept before anything else is sent; employees follow in a background job.
	_commit_for_hadir()
	frappe.enqueue("hadir_erpnext.pairing.push_members_job", queue="short", enqueue_after_commit=True)
	# Zero setup (owner 12-29): customers flow to Hadir by themselves, existing ones first.
	if settings().sync_contacts:
		frappe.enqueue("hadir_erpnext.pairing.import_customers_job", queue="long", enqueue_after_commit=True)
	# Owner, 2026-12-31: the merchant's first payment never waits for the first heartbeat. The rights come as the last
	# step of pairing (in the answer when Hadir sends them, else one heartbeat now); a failure is logged and the
	# scheduled heartbeat brings them a few minutes later.
	try:
		if "rights" in answer:
			_store_rights(answer.get("rights") or [])
		else:
			heartbeat(members=False)
		frappe.cache().set_value("hadir_rights_refreshed_at", int(time.time()))
		_commit_for_hadir()
	except Exception:
		frappe.log_error(title="Hadir Chat pairing: rights", message=frappe.get_traceback())
	# What «حاضر AI» learns by itself: the company and the web pages, right after pairing (the job sends them later
	# when Hadir is not ready).
	frappe.enqueue("hadir_erpnext.facts.push_learning", enqueue_after_commit=True)
	return answer.get("account") or {}


def refresh_rights_once():
	"""On a call refused for a right Hadir has not listed yet: one heartbeat to fetch the rights, at most once a minute,
	so a merchant's first payment after pairing is not refused. True when it asked Hadir."""
	now = int(time.time())
	if now - int(frappe.cache().get_value("hadir_rights_refreshed_at") or 0) < 60:
		return False
	frappe.cache().set_value("hadir_rights_refreshed_at", now)
	try:
		heartbeat(members=False)
	except Exception:
		frappe.log_error(title="Hadir Chat: rights refresh", message=frappe.get_traceback())
		return False
	return True


def _share_key_owners():
	members = frappe.get_all("Hadir Member Key", filters={"made_by_app": 1}, pluck="user")
	return sorted(set(members) | {ai_user_name(), bot_user_name()})


def delete_share_keys():
	"""Every Document Share Key the app made (through invoice_share_link, by the app's users or an employee's
	app-made key), v4 §E12."""
	for name in frappe.get_all(
		"Document Share Key",
		filters={"reference_doctype": "Sales Invoice", "owner": ["in", _share_key_owners()]},
		pluck="name",
	):
		frappe.delete_doc("Document Share Key", name, ignore_permissions=True, force=True)


def push_members_job():
	"""Background: link every employee after pairing; a failure is logged and the heartbeat retries."""
	try:
		push_members(first=True)
	except Exception as e:  # logged, not raised: the heartbeat's sync_members retries
		frappe.log_error(title="Hadir Chat employees", message=_safe(e))


def do_unpair():
	frappe.only_for("System Manager")
	try:
		if is_paired():
			client().request("DELETE", "/api/v1/hadir/erpnext/pair")
	except HadirError as e:
		frappe.log_error(title="Hadir Chat unpair", message=_safe(e))
	_forget_pairing()


def _forget_pairing():
	"""This site forgets its pairing, whatever Hadir answered."""
	# Whatever Hadir answered: every secret this app made is cleared, employees' included
	# (the app made those only after the employee opted in, and never over a key it did not make).
	for user in frappe.get_all("Hadir Member Key", filters={"made_by_app": 1}, pluck="user"):
		_revoke(user)
	for user in (*AI_USERS, *BOT_USERS):
		if frappe.db.exists("User", user):
			_revoke(user)
			frappe.db.set_value("User", user, "enabled", 0)
	# Rows kept for the two technical users, so a later pairing knows the app made them.
	frappe.db.delete("Hadir Member Key", {"role": "member"})
	delete_share_keys()
	# Every employee link ends with the pairing.
	for user in frappe.get_all("User", filters={"hadir_link_state": ["is", "set"]}, pluck="name"):
		frappe.db.set_value("User", user, "hadir_link_state", "unmapped", update_modified=False)
	s = settings()
	s.pairing_id = s.events_url = None
	s.engine_settings = s.members_synced_at = None
	frappe.cache().delete_value("hadir_widget_identity_secret")
	frappe.cache().delete_keys("hadir_website_config:")
	frappe.db.set_default(LINKED_SITE_KEY, "")
	s.pairing_secret = None
	s.paired = 0
	s.flags.ignore_permissions = True
	s.save()


# ---------------------------------------------------------------- members
def _member_row(user):
	"""The employee as Hadir links them: by the User name (the login, which cannot be renamed casually),
	confirmed by the employee inside Hadir (contract v3). The email is for display only: whoever can edit
	a user can change it, so it must never decide whose Hadir account an ERPNext employee becomes."""
	return {
		"external_user_id": user.name,
		"login": user.name,
		"match_by": "login",
		"display_email": user.email,
		"full_name": user.full_name,
		"enabled": bool(user.enabled),
		"user_type": user.user_type,
	}


def push_members(users=None, first=False):
	if not is_paired():
		return
	if users is None:
		filters = {"user_type": "System User"}
		if not first:
			filters["enabled"] = 1
		users = frappe.get_all(
			"User",
			filters=filters,
			fields=["name", "email", "full_name", "enabled", "user_type"],
		)
	users = [u for u in users if u.name not in SKIP_USERS and u.user_type == "System User"]
	for i in range(0, len(users), MEMBERS_PER_CALL):
		chunk = users[i : i + MEMBERS_PER_CALL]
		answer = client().request(
			"PUT", "/api/v1/hadir/erpnext/members", {"members": [_member_row(u) for u in chunk]}
		)
		by_name = {u.name: u for u in chunk}
		for row in answer.get("members") or []:
			user = by_name.get(row.get("external_user_id"))
			if not user:
				continue
			_store_link_state(user.name, row.get("status"))
			frappe.db.set_value(
				"User",
				user.name,
				"hadir_pending_admin",
				1 if row.get("pending_admin_confirmation") else 0,
				update_modified=False,
			)


# Contract v4.1 §3: mapping only says who a reply sent from ERPNext is attributed to; it grants nothing.
LINK_STATES = ("mapped", "unmapped", "blocked")


def _store_link_state(user, status):
	"""The engine's answer for this employee (contract v3 §2), shown read-only on the User."""
	state = status if status in LINK_STATES else "unmapped"
	if frappe.db.get_value("User", user, "hadir_link_state") != state:
		frappe.db.set_value("User", user, "hadir_link_state", state, update_modified=False)


def read_member_states():
	"""Heartbeat said members_changed: read GET members/status?since= and store each state."""
	s = settings()
	since = s.members_synced_at or ""
	answer = client().request(
		"GET",
		"/api/v1/hadir/erpnext/members/status" + (f"?since={frappe.utils.quote(since)}" if since else ""),
	)
	for row in answer.get("members") or []:
		name = row.get("external_user_id")
		if name and frappe.db.exists("User", name):
			_store_link_state(name, row.get("status"))
			frappe.db.set_value(
				"User",
				name,
				"hadir_pending_admin",
				1 if row.get("pending_admin_confirmation") else 0,
				update_modified=False,
			)
	frappe.db.set_single_value("Hadir Settings", "members_synced_at", frappe.utils.now_datetime().isoformat())


# ---------------------------------------------------------------- website chat (owner item 5, contract R9)
def website_config(inbox_id=None):
	"""Hadir's signed website config, cached for its ttl (≤ 300 s). With an inbox: also that channel's website token and
	identity secret; the secret is kept in the site cache only, never in a page or a log."""
	import json

	key = f"hadir_website_config:{inbox_id or ''}"
	cached = frappe.cache().get_value(key)
	if cached:
		return json.loads(cached)
	if not is_paired():
		return {}
	path = "/api/v1/hadir/erpnext/website_config" + (f"?inbox_id={int(inbox_id)}" if inbox_id else "")
	data = client().get_signed_answer(path)
	widget = data.get("widget") or {}
	secret = widget.pop("identity_secret", None)
	ttl = min(int(data.get("ttl") or 300), 300)
	if inbox_id and secret:
		frappe.cache().set_value("hadir_widget_identity_secret", secret, expires_in_sec=24 * 3600)
	frappe.cache().set_value(key, json.dumps(data), expires_in_sec=ttl)
	return data


def widget_channels():
	try:
		return (website_config() or {}).get("channels") or []
	except HadirError:
		return []


@frappe.whitelist()
def widget_channel_options():
	"""The website channels, for the settings page (an administrator only)."""
	frappe.only_for("System Manager")
	return [{"inbox_id": c.get("inbox_id"), "name": c.get("name")} for c in widget_channels()]


def widget_page_data(path, lang, user):
	"""What one website page needs to start the chat, or None: off, unpaired, not on the plan, or this page left out.
	A signed-in website user gets name, email and the identifier hash signed HERE; a visitor gets nothing personal."""
	import hashlib
	import hmac

	s = settings()
	if not (s.paired and s.widget_enabled):
		return None

	def paths(value):
		return [p.strip() for p in (value or "").split(",") if p.strip().startswith("/")]

	include, exclude = paths(s.widget_include), paths(s.widget_exclude)
	if include and not any(path == p or path.startswith(p.rstrip("/") + "/") for p in include):
		return None
	if any(path == p or path.startswith(p.rstrip("/") + "/") for p in exclude):
		return None
	inbox_id = s.widget_inbox
	if not inbox_id:
		channels = widget_channels()
		if len(channels) != 1:
			return None
		inbox_id = channels[0].get("inbox_id")  # zero setup: the only website channel
	try:
		data = website_config(inbox_id)
	except HadirError:
		return None
	widget = data.get("widget") or {}
	base_url, sdk_path = data.get("base_url") or "", data.get("sdk_path") or "/packs/js/sdk.js"
	if not (widget.get("website_token") and base_url.startswith("https://") and sdk_path.startswith("/")):
		return None
	if not (data.get("plan") or {}).get("widget", True):
		return None
	arabic = (lang or "").startswith("ar")
	page = {
		"baseUrl": base_url,
		"sdkPath": sdk_path,
		"websiteToken": widget["website_token"],
		"locale": "ar" if arabic else "en",
		"dir": "rtl" if arabic else "ltr",
		"showOnMobile": not s.widget_hide_on_phones,
		"source": "erpnext",
	}
	secret = frappe.cache().get_value("hadir_widget_identity_secret")
	if user and user != "Guest" and secret:
		# Contract v6.8: a website user linked to a Customer is that store customer («erpnext:<site>:<Customer>:<user>»); any other
		# user keeps today's identifier, which signs the session but proves no store customer.
		customer = website_customer(user)
		identifier = store_identifier(customer, user) if customer else f"erpnext-{frappe.local.site}-{user}"
		page["user"] = {
			"identifier": identifier,
			"identifier_hash": hmac.new(secret.encode(), identifier.encode(), hashlib.sha256).hexdigest(),
			"name": frappe.db.get_value("User", user, "full_name") or "",
			"email": user if "@" in user else "",
		}
	return page


LINKED_SITE_KEY = "hadir_erpnext_linked_site"


def linked_site_host():
	"""The host of the site address saved when this site was linked to Hadir (owner, 2027-01-02): never the address of
	the page or request the customer opened. A site linked before 0.4.0 has none saved: its configured host_name, then
	its site name, both independent of any request."""
	from urllib.parse import urlsplit

	saved = frappe.db.get_default(LINKED_SITE_KEY) or frappe.conf.get("host_name") or ""
	host = urlsplit(saved if "://" in saved else f"https://{saved}").hostname if saved else None
	return (host or frappe.local.site or "").lower()


def store_identifier(customer, user):
	"""Contract v6.8: erpnext:<site>:<customer>:<user>, each part percent-encoded on its own (RFC 3986). The site is the
	host of the address saved when the site was linked (linked_site_host), lower-case, with no scheme, port or path."""
	from urllib.parse import quote

	host = linked_site_host()
	return "erpnext:" + ":".join(quote(str(part), safe="") for part in (host, customer, user))


def website_customer(user):
	"""The Customer a website user belongs to: the Customer's portal users, else the user's Contact linked to a
	Customer. None when the user is no customer."""
	if not user or user == "Guest":
		return None
	if frappe.db.exists("DocType", "Portal User"):
		found = frappe.db.get_value("Portal User", {"user": user, "parenttype": "Customer"}, "parent")
		if found:
			return found
	contact = frappe.db.get_value("Contact", {"user": user}, "name")
	if contact:
		return frappe.db.get_value(
			"Dynamic Link",
			{"parenttype": "Contact", "parent": contact, "link_doctype": "Customer"},
			"link_name",
		)
	return None


def apply_widget_recommended(values):
	"""Hadir's «تشغيل الموصى به» (heartbeat settings.widget_recommended): switches the website chat on once, unless an
	administrator already set it by hand; a later false never turns it off."""
	s = settings()
	if (
		not (isinstance(values, dict) and values.get("widget_recommended"))
		or s.widget_set_by_hand
		or s.widget_recommended_applied
	):
		return
	frappe.db.set_single_value(
		"Hadir Settings",
		{
			"widget_enabled": 1,
			"widget_recommended_applied": 1,
			"widget_note": "شغّلناه من حاضر (تشغيل الموصى به)",
		},
	)


def store_engine_settings(values):
	"""The settings an administrator chose in Hadir (§6), from the heartbeat or settings_changed."""
	import json

	if isinstance(values, dict):
		frappe.db.set_single_value(
			"Hadir Settings", "engine_settings", json.dumps(values, ensure_ascii=False, sort_keys=True)
		)


def _store_rights(rights):
	import json

	raw = frappe.db.get_single_value("Hadir Settings", "engine_settings")
	try:
		values = json.loads(raw) if raw else {}
	except ValueError:
		values = {}
	values["rights"] = sorted(set(rights))
	frappe.db.set_single_value(
		"Hadir Settings", "engine_settings", json.dumps(values, ensure_ascii=False, sort_keys=True)
	)
	apply_automation_rights(values["rights"])


def engine_setting(key, default=None):
	import json

	raw = frappe.db.get_single_value("Hadir Settings", "engine_settings")
	try:
		return (json.loads(raw) if raw else {}).get(key, default)
	except ValueError:
		return default


def revoke_employee_keys():
	"""Contract v4.1 §2: per-employee keys are gone. Revoke every employee key the app minted (heartbeat
	revoke_employee_keys, the 0.3.0 patch, unpairing)."""
	for user in frappe.get_all(
		"Hadir Member Key", filters={"role": "member", "made_by_app": 1}, pluck="user"
	):
		_revoke(user)
	frappe.db.delete("Hadir Member Key", {"role": "member"})


def _rotate_company_keys():
	body = {}
	for role, getter in (("ai", _ai_user), ("automation", _bot_user)):
		user = getter()
		if _due(user, role):
			api_key, api_secret = _keys(user)
			body[role] = {"user": user, "api_key": api_key, "api_secret": api_secret}
	if body:
		_commit_for_hadir()
		try:
			answer = client().request("PUT", "/api/v1/hadir/erpnext/company_credentials", body)
		except HadirError:
			for value in body.values():
				_revoke(value["user"])
			_commit_for_hadir()
			raise
		for role, value in body.items():
			if answer.get("status") != "stored":
				_revoke(value["user"])
			_record(value["user"], role, answer.get("status") or "pending")


# ---------------------------------------------------------------- heartbeat (scheduler, */15)
def heartbeat(members=True):
	"""members=False: the rights-only call at the end of pairing and on a refused right; employees stay with the job."""
	if members:
		retry_contacts()
	if not is_paired():
		return
	try:
		answer = client().request(
			"POST",
			"/api/v1/hadir/erpnext/heartbeat",
			{
				"versions": _versions(),
				"app_version": _app_version(),
				"module_version": _app_version(),
				"apps": frappe.get_installed_apps(),
				"mcp": _mcp(),
				"time_zone": _time_zone(),
				"companies": _companies(),
				"company": _default_company(),
				**_site_identity(),
				"features": _features(),
				"capabilities": list(CAPABILITIES),
			},
		)
		store_engine_settings(answer.get("settings"))
		apply_widget_recommended(answer.get("settings"))
		if "rights" in answer and sorted(answer.get("rights") or []) != sorted(
			engine_setting("rights", []) or []
		):
			_store_rights(answer.get("rights") or [])
		if members and answer.get("sync_members"):
			push_members(first=True)
		if members and answer.get("members_changed"):
			read_member_states()
		_rotate_company_keys()
		if answer.get("revoke_employee_keys"):
			revoke_employee_keys()
	except HadirError as e:
		if e.code == "system_changed" or (e.status == 404 and e.code == "unknown_pairing"):
			# system_changed: Hadir is paired with another site (this one was copied or restored).
			# unknown_pairing (404, Session 2 2026-12-30): Hadir no longer knows this pairing (connected again to
			# another site, or removed in Hadir). Either way this one forgets the pairing, and Hadir Settings says so
			# until an administrator connects it again. Any other 404 is only logged: a passing error never disconnects.
			frappe.log_error(
				title="Hadir Chat heartbeat",
				message=f"Hadir Chat no longer knows this site ({e.code}); connect it again.",
			)
			_forget_pairing()
			frappe.db.set_single_value("Hadir Settings", "lost_reason", e.code)
			frappe.db.commit()
			return
		# Logged, not raised: the next run tries again.
		frappe.log_error(title="Hadir Chat heartbeat", message=_safe(e))


# ---------------------------------------------------------------- doc-event hints (after commit)
def hint(doc, method=None):
	if doc.doctype not in EVENT_DOCTYPES or not is_paired():
		return
	if doc.doctype == "User" and (doc.name in SKIP_USERS or doc.user_type != "System User"):
		return
	event = method
	if doc.doctype == "User" and method == "on_update" and doc.has_value_changed("email"):
		event = "login/email changed"  # a linked employee goes back to pending_confirmation (v3 §2)
	links = (
		[{"link_doctype": link.link_doctype, "link_name": link.link_name} for link in doc.get("links") or []]
		if doc.doctype in ("Contact", "Address")
		else None
	)
	frappe.enqueue(
		"hadir_erpnext.pairing.send_hints",
		queue="short",
		enqueue_after_commit=True,
		events=[
			{
				"doctype": doc.doctype,
				"name": doc.name,
				"event": event,
				**({"links": links} if links is not None else {}),
				"modified": str(doc.modified),
				"company": doc.get("company") or None,
				# A v16 Sales Invoice made at the point of sale is a POS sale (contract R6): counted once.
				**({"source": "pos"} if doc.doctype in ("POS Invoice",) or doc.get("is_pos") else {}),
				**({"is_return": 1} if doc.get("is_return") else {}),
			}
		],
	)


def hint_user_renamed(doc, method=None, old=None, new=None, merge=False):
	"""User after_rename: the login changed, so a linked employee must confirm again (v3 §2)."""
	if not is_paired() or doc.name in SKIP_USERS:
		return
	frappe.enqueue(
		"hadir_erpnext.pairing.send_hints",
		queue="short",
		enqueue_after_commit=True,
		events=[
			{
				"doctype": "User",
				"name": new or doc.name,
				"old_name": old,
				"event": "login/email changed",
				"modified": str(frappe.utils.now_datetime()),
			}
		],
	)


def hint_bin(doc, method=None):
	"""Stock Ledger Entry after_insert: hint the Bin of (item, warehouse), for «back in stock» at once."""
	if not is_paired() or not doc.get("item_code") or not doc.get("warehouse"):
		return
	frappe.enqueue(
		"hadir_erpnext.pairing.send_hints",
		queue="short",
		enqueue_after_commit=True,
		events=[
			{
				"doctype": "Bin",
				"name": doc.item_code,
				"warehouse": doc.warehouse,
				"event": "changed",
				"modified": str(frappe.utils.now_datetime()),
				"company": doc.get("company") or None,
			}
		],
	)


def send_hints(events):
	try:
		for i in range(0, len(events), EVENTS_PER_CALL):
			client().request(
				"POST",
				"/api/v1/hadir/erpnext/events",
				{"events": events[i : i + EVENTS_PER_CALL], "time_zone": _time_zone()},
				timeout=HINT_TIMEOUT,
			)
	except HadirError as e:
		# Best effort: the engine also polls by `modified` every 5 minutes.
		frappe.log_error(title="Hadir Chat event hint", message=_safe(e))


# ---------------------------------------------------------------- customers after commit
def queue_customer(doc, method=None):
	"""Customer after_insert / on_update: sent after the commit, so saving never waits for Hadir."""
	if not settings().sync_contacts:
		return
	frappe.enqueue(
		"hadir_erpnext.pairing.send_customer", queue="short", enqueue_after_commit=True, name=doc.name
	)


MAX_TRIES = 8  # a customer that still fails after 8 runs (2 hours) is left out; saving it again retries it


def _customer_phone_email(doc):
	"""The customer's own fields first, then its primary contact, then any linked Contact or Address."""
	phone, email = doc.get("mobile_no") or doc.get("phone"), doc.get("email_id")
	if phone and email:
		return phone, email
	links = frappe.get_all(
		"Dynamic Link",
		filters={
			"link_doctype": "Customer",
			"link_name": doc.name,
			"parenttype": ["in", ["Contact", "Address"]],
		},
		fields=["parent", "parenttype"],
	)
	for link in links:
		if link.parenttype == "Contact":
			row = (
				frappe.db.get_value("Contact", link.parent, ["mobile_no", "phone", "email_id"], as_dict=True)
				or {}
			)
			phone = phone or row.get("mobile_no") or row.get("phone")
			email = email or row.get("email_id")
		else:
			row = frappe.db.get_value("Address", link.parent, ["phone", "email_id"], as_dict=True) or {}
			phone = phone or row.get("phone")
			email = email or row.get("email_id")
	return phone, email


def _customer_attributes(doc):
	city = None
	if doc.get("customer_primary_address"):
		city = frappe.db.get_value("Address", doc.customer_primary_address, "city")
	return {
		"erpnext_customer": doc.name,
		"company": doc.customer_name if doc.get("customer_type") == "Company" else None,
		"customer_group": doc.get("customer_group"),
		"territory": doc.get("territory"),
		"tax_id": doc.get("tax_id"),
		"city": city,
		"language": doc.get("language"),
	}


def _contact_row(doc):
	phones, emails = _all_phones_emails(doc)
	return {
		"external_id": doc.name,
		"name": doc.customer_name,
		"phones": phones,
		"emails": emails,
		"custom_attributes": {k: v for k, v in _customer_attributes(doc).items() if v},
	}


def _all_phones_emails(doc):
	"""Every phone and email of the customer: its own fields, its Contacts and its Addresses (ERPNext E9)."""
	phones, emails = [], []

	def add(lst, value):
		if value and value not in lst:
			lst.append(value)

	add(phones, doc.get("mobile_no"))
	add(phones, doc.get("phone"))
	add(emails, doc.get("email_id"))
	links = frappe.get_all(
		"Dynamic Link",
		filters={
			"link_doctype": "Customer",
			"link_name": doc.name,
			"parenttype": ["in", ["Contact", "Address"]],
		},
		fields=["parent", "parenttype"],
	)
	for link in links:
		if link.parenttype == "Contact":
			for row in frappe.get_all("Contact Phone", filters={"parent": link.parent}, pluck="phone"):
				add(phones, row)
			for row in frappe.get_all("Contact Email", filters={"parent": link.parent}, pluck="email_id"):
				add(emails, row)
		else:
			row = frappe.db.get_value("Address", link.parent, ["phone", "email_id"], as_dict=True) or {}
			add(phones, row.get("phone"))
			add(emails, row.get("email_id"))
	return phones, emails


def send_customers(names):
	"""Customers to Hadir Chat: through the pairing (signed, ≤ 100 a call) when paired, else through the
	pasted API key. Refused rows (an invalid phone) are not retried; failures are retried by the heartbeat."""
	docs = [frappe.get_doc("Customer", n) for n in names if frappe.db.exists("Customer", n)]
	rows = [r for r in (_contact_row(d) for d in docs) if r["phones"] or r["emails"]]
	for d in docs:
		if not any(r["external_id"] == d.name for r in rows):
			_forget_retry(d.name)
	if not rows:
		return
	if is_paired():
		for i in range(0, len(rows), 100):
			chunk = rows[i : i + 100]
			try:
				answer = client().request("POST", "/api/v1/hadir/erpnext/contacts", {"contacts": chunk})
			except HadirError as e:
				for r in chunk:
					_retry_later(r["external_id"])
				frappe.log_error(title="Hadir Chat contact push", message=_safe(e))
				continue
			for result in answer.get("results") or []:
				if result.get("status") == "refused":
					frappe.log_error(
						title="Hadir Chat contact refused",
						message=f"reason: {result.get('reason') or 'unknown'}",
					)
				_forget_retry(result.get("external_id"))
		return
	for d in docs:
		send_customer(d.name)


def _retry_later(name):
	tries = frappe.cache().hincrby(RETRY_KEY + ":tries", name, 1)
	if tries > MAX_TRIES:
		_forget_retry(name)
	else:
		frappe.cache().sadd(RETRY_KEY, name)


def send_customer(name):
	"""One customer: through the pairing when paired, else the pasted API key (public API)."""
	if is_paired():
		return send_customers([name])
	from .api import _client

	doc = frappe.get_doc("Customer", name)
	phone, email = _customer_phone_email(doc)
	if not (phone or email):
		_forget_retry(name)
		return
	try:
		_client().upsert_contact(
			name=doc.customer_name,
			phone=phone,
			email=email,
			identifier=f"erpnext-customer-{doc.name}",
			custom_attributes=_customer_attributes(doc),
		)
		_forget_retry(name)
	except HadirError as e:
		if e.status in (400, 404, 409, 422):
			# Refused as it is (an invalid phone, a duplicate): retrying the same data cannot help.
			_forget_retry(name)
			frappe.log_error(title="Hadir Chat contact refused", message=_safe(e))
			return
		_retry_later(name)
		frappe.log_error(title="Hadir Chat contact push", message=_safe(e))


def _forget_retry(name):
	frappe.cache().srem(RETRY_KEY, name)
	frappe.cache().hdel(RETRY_KEY + ":tries", name)


def queue_linked_customers(doc, method=None):
	"""Contact / Address on_update: the phones and emails of their customers changed."""
	if not settings().sync_contacts:
		return
	for link in doc.get("links") or []:
		if link.link_doctype == "Customer":
			frappe.enqueue(
				"hadir_erpnext.pairing.send_customer",
				queue="short",
				enqueue_after_commit=True,
				name=link.link_name,
			)


@frappe.whitelist(methods=["POST"])
def import_customers_now():
	"""«Import now»: every existing customer to Hadir Chat, in the background, 200 at a time."""
	frappe.only_for("System Manager")
	if not settings().sync_contacts:
		frappe.throw(_("Turn on «Send customers to Hadir Chat» first."))
	frappe.enqueue("hadir_erpnext.pairing.import_customers_job", queue="long", enqueue_after_commit=True)
	return {"queued": frappe.db.count("Customer", {"disabled": 0})}


def import_customers_job(start=0, size=200):
	names = frappe.get_all(
		"Customer",
		filters={"disabled": 0},
		pluck="name",
		order_by="creation asc",
		start=start,
		page_length=size,
	)
	send_customers(names)
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- a long import keeps each sent page
	if len(names) == size:
		frappe.enqueue(
			"hadir_erpnext.pairing.import_customers_job", queue="long", start=start + size, size=size
		)


def retry_contacts():
	names = [n.decode() if isinstance(n, bytes) else n for n in (frappe.cache().smembers(RETRY_KEY) or [])][
		:200
	]
	gone = [n for n in names if not frappe.db.exists("Customer", n)]
	for name in gone:
		_forget_retry(name)
	send_customers([n for n in names if n not in gone])


def before_uninstall():
	"""Uninstall: every secret the app made is cleared and its users switched off. Their names stay in Frappe's
	defaults (OWN_USERS_DEFAULT), so a reinstall takes them back."""
	own = [
		user
		for user in (*AI_USERS, *BOT_USERS)
		if frappe.db.exists("User", user) and frappe.db.exists("Hadir Member Key", {"user": user})
	]
	if own:
		frappe.db.set_default(OWN_USERS_DEFAULT, json.dumps(sorted(set(own) | _own_users_from_before())))
	for user in frappe.get_all("Hadir Member Key", filters={"made_by_app": 1}, pluck="user"):
		_revoke(user)
	for user in (*AI_USERS, *BOT_USERS):
		if frappe.db.exists("User", user):
			_revoke(user)
			frappe.db.set_value("User", user, "enabled", 0)
