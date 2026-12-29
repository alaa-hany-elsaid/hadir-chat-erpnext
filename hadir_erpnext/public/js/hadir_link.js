// «Link my account to Hadir Chat» on the employee's own User page (contract v4 §A):
// 1. the app asks Hadir for a single-use link and opens it; 2. in Hadir, signed in as themselves, the
// employee checks the ERPNext login shown and presses «تأكيد»; 3. Hadir shows a one-time code, which the
// employee types back here. Only then is the account linked.
frappe.ui.form.on("User", {
	refresh(frm) {
		if (frm.doc.name !== frappe.session.user || frm.doc.user_type !== "System User") return;
		if (frm.doc.hadir_link_state === "linked") return;
		const ask_code = () => {
			const d = new frappe.ui.Dialog({
				title: __("Type the code from Hadir Chat"),
				fields: [
					{
						fieldtype: "HTML",
						options: `<p>${__(
							"After you pressed «تأكيد» in Hadir Chat, it shows a 6-character code (valid for 10 minutes). Type it here."
						)}</p>`,
					},
					{ fieldname: "code", fieldtype: "Data", label: __("Code"), reqd: 1, length: 6 },
				],
				primary_action_label: __("Finish linking"),
				primary_action: async (values) => {
					await frappe.call({
						method: "hadir_erpnext.pairing.complete_my_link",
						type: "POST",
						args: { code: values.code },
					});
					d.hide();
					frappe.show_alert({ message: __("Your account is linked to Hadir Chat"), indicator: "green" });
					frm.reload_doc();
				},
			});
			d.show();
		};
		frm.add_custom_button(__("Link my account to Hadir Chat"), async () => {
			const r = await frappe.call({ method: "hadir_erpnext.pairing.link_my_account", type: "POST" });
			const link = r.message || {};
			if (link.url) window.open(link.url, "_blank", "noopener");
			ask_code();
		});
		if (frm.doc.hadir_link_state === "pending_confirmation") {
			frm.add_custom_button(__("I have the code from Hadir Chat"), ask_code);
		}
	},
});
