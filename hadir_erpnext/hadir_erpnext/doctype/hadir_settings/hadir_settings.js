// «Hadir Settings»: connect with the code from Hadir Chat, and one switch for the chat on the website.
frappe.ui.form.on("Hadir Settings", {
	async refresh(frm) {
		if (!frm.doc.paired) {
			frm.add_custom_button(__("Connect"), async () => {
				if (!frm.doc.pairing_code)
					return frappe.msgprint(__("Paste the code from Hadir Chat first."));
				const r = await frappe.call({
					method: "hadir_erpnext.api.pair",
					type: "POST",
					args: { code: frm.doc.pairing_code },
				});
				frappe.show_alert({
					message: __("Connected to Hadir Chat: {0}", [(r.message && r.message.name) || ""]),
					indicator: "green",
				});
				frm.reload_doc();
			});
			return;
		}
		frm.add_custom_button(
			__("Send my team again"),
			async () => {
				await frappe.call({ method: "hadir_erpnext.api.link_every_employee", type: "POST" });
				frappe.show_alert({ message: __("Sending your team to Hadir Chat"), indicator: "green" });
			},
			__("Advanced")
		);
		frm.add_custom_button(
			__("Send existing customers again"),
			async () => {
				const r = await frappe.call({ method: "hadir_erpnext.pairing.import_customers_now", type: "POST" });
				frappe.show_alert({
					message: __("{0} customers are being sent to Hadir Chat", [(r.message && r.message.queued) || 0]),
					indicator: "green",
				});
			},
			__("Advanced")
		);
		frm.add_custom_button(
			__("Disconnect"),
			() =>
				frappe.confirm(__("Disconnect ERPNext from Hadir Chat?"), async () => {
					await frappe.call({ method: "hadir_erpnext.api.unpair", type: "POST" });
					frm.reload_doc();
				}),
			__("Advanced")
		);
		// The website channel is asked for only when there are several; the only one is used by itself.
		const r = await frappe.call({ method: "hadir_erpnext.pairing.widget_channel_options" });
		const channels = (r.message || []);
		frm.set_value("widget_channel_count", channels.length);
		if (channels.length > 1) {
			frm.set_df_property("widget_inbox", "fieldtype", "Select");
			frm.set_df_property("widget_inbox", "options", [""].concat(channels.map((c) => `${c.inbox_id}`)));
			frm.set_df_property(
				"widget_inbox",
				"description",
				channels.map((c) => `${c.inbox_id}: ${frappe.utils.escape_html(c.name || "")}`).join(" · ")
			);
		}
	},
});
