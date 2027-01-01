// «Hadir Settings»: connect with the code from Hadir Chat, and one switch for the chat on the website.
// The connection as a status line, like Odoo (owner, 2026-12-29): not a checkbox merchants could think they can untick.
const hadirConnectionStatus = (frm) => {
	const field = frm.get_field("connection_status");
	if (!field) return;
	if (frm.doc.paired) {
		field.$wrapper.html(
			`<div class="d-flex align-items-center gap-2 mb-2"><span class="text-success fw-bold">${__(
				"✓ Connected to Hadir Chat"
			)}</span>` +
				`<button type="button" class="btn btn-xs btn-default text-danger hadir-disconnect">${__(
					"Disconnect"
				)}</button></div>`
		);
		field.$wrapper.find(".hadir-disconnect").on("click", () =>
			frappe.confirm(
				__(
					"Disconnect ERPNext from Hadir Chat? Customer notifications and the chat on your website stop until you connect again."
				),
				async () => {
					await frappe.call({ method: "hadir_erpnext.api.unpair", type: "POST" });
					frm.reload_doc();
				}
			)
		);
	} else {
		const lost = {
			unknown_pairing: __("No longer connected to Hadir Chat — connect again."),
			system_changed: __(
				"This site is not the one connected to Hadir Chat. Connect it again with a new code from Hadir Chat."
			),
		}[frm.doc.lost_reason];
		field.$wrapper.html(
			(lost
				? `<div class="text-warning fw-bold mb-1">${frappe.utils.escape_html(lost)}</div>`
				: "") +
				`<div class="text-muted mb-2">${__(
					"Not connected: paste the code from Hadir Chat."
				)}</div>`
		);
	}
};

frappe.ui.form.on("Hadir Settings", {
	async refresh(frm) {
		hadirConnectionStatus(frm);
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
					message: __("Connected to Hadir Chat: {0}", [
						(r.message && r.message.name) || "",
					]),
					indicator: "green",
				});
				frm.reload_doc();
			});
			return;
		}
		frm.add_custom_button(
			__("Send my team again"),
			async () => {
				await frappe.call({
					method: "hadir_erpnext.api.link_every_employee",
					type: "POST",
				});
				frappe.show_alert({
					message: __("Sending your team to Hadir Chat"),
					indicator: "green",
				});
			},
			__("Advanced")
		);
		frm.add_custom_button(
			__("Send existing customers again"),
			async () => {
				const r = await frappe.call({
					method: "hadir_erpnext.pairing.import_customers_now",
					type: "POST",
				});
				frappe.show_alert({
					message: __("{0} customers are being sent to Hadir Chat", [
						(r.message && r.message.queued) || 0,
					]),
					indicator: "green",
				});
			},
			__("Advanced")
		);
		// The website channel is asked for only when there are several; the only one is used by itself.
		const r = await frappe.call({ method: "hadir_erpnext.pairing.widget_channel_options" });
		const channels = r.message || [];
		// Not frm.set_value: a value shown for the layout only must not mark the form unsaved («لم يتم الحفظ»).
		if (frm.doc.widget_channel_count !== channels.length) {
			frm.doc.widget_channel_count = channels.length;
			frm.refresh_fields(); // the channel picker depends on it
		}
		if (channels.length > 1) {
			frm.set_df_property("widget_inbox", "fieldtype", "Select");
			frm.set_df_property(
				"widget_inbox",
				"options",
				[""].concat(channels.map((c) => `${c.inbox_id}`))
			);
			frm.set_df_property(
				"widget_inbox",
				"description",
				channels
					.map((c) => `${c.inbox_id}: ${frappe.utils.escape_html(c.name || "")}`)
					.join(" · ")
			);
		}
	},
});
