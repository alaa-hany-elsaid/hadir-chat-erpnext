// «اربط حسابي بحاضر» on the employee's own User page: Hadir Chat links an ERPNext employee by login,
// and the employee confirms it inside Hadir Chat, signed in as themselves (contract v3 §2).
frappe.ui.form.on("User", {
	refresh(frm) {
		if (frm.doc.name !== frappe.session.user || frm.doc.user_type !== "System User") return;
		if (frm.doc.hadir_link_state === "linked") return;
		frm.add_custom_button(__("Link my account to Hadir Chat"), async () => {
			const r = await frappe.call({ method: "hadir_erpnext.pairing.link_my_account", type: "POST" });
			const link = r.message || {};
			if (link.url) window.open(link.url, "_blank", "noopener");
			frappe.msgprint({
				title: __("Confirm in Hadir Chat"),
				message: __(
					"Sign in to Hadir Chat as yourself and press «تأكيد». If the page did not open, enter this code in Hadir Chat: {0} (valid for 15 minutes).",
					[`<bdi>${frappe.utils.escape_html(link.code || "")}</bdi>`]
				),
				indicator: "blue",
			});
			frm.reload_doc();
		});
	},
});
