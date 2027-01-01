// «Send message» («أرسل رسالة») on the customer, quotation, sales order, invoice, delivery note, payment, lead and POS
// invoice.
// Connected with the code (contract R10): the channels and approved templates come from Hadir Chat, Hadir uses the
// customer's open conversation or opens one, reads the phone from the record's own contact and attaches the record's
// PDF from ERPNext's own print format. Connected without the code: the previous way (a pasted access key).
// «أرسل رسالة» (0.4.0, contract v5): one dialog for every channel of the Hadir workspace. «تلقائي: أنسب قناة» first and
// chosen; a channel that cannot send now is listed greyed with its reason; the template list only when the chosen
// channel needs one; email asks for a subject; the PDF only for the document's own customer.
const hadirSendThroughPairing = (frm, info) => {
	const rows = info.rows || [];
	const usable = rows.filter((r) => r.state !== "disabled");
	const unusable = rows.filter((r) => r.state === "disabled");
	const rowOf = (value) => rows.find((r) => r.value === value) || {};
	const templatesOf = (row) =>
		(row.needs_template && info.templates[String(row.inbox_id)]) || [];
	const who = info.recipient || {};
	const reasons = unusable
		.map(
			(r) =>
				`<div class="text-muted" style="margin-bottom:4px"><b>${frappe.utils.escape_html(
					r.label
				)}</b>: ${frappe.utils.escape_html(r.reason_text || "")}</div>`
		)
		.join("");
	const d = new frappe.ui.Dialog({
		title: __("Send message"),
		fields: [
			{
				fieldname: "to_name",
				fieldtype: "Data",
				label: __("Send to"),
				read_only: 1,
				default: [who.name, who.phone, who.email].filter(Boolean).join(" · "),
			},
			{
				fieldname: "channel",
				fieldtype: "Select",
				label: __("Send through"),
				options: usable.map((r) => ({ value: r.value, label: r.label })),
				reqd: 1,
				default: usable.length ? usable[0].value : "",
				onchange: () => refresh(),
			},
			{ fieldname: "channel_note", fieldtype: "HTML" },
			{
				fieldname: "template_id",
				fieldtype: "Select",
				label: __("Template"),
				options: [],
			},
			{
				fieldname: "values",
				fieldtype: "Small Text",
				label: __("Values"),
				description: __("One per line, in order: {{1}}, {{2}}, ..."),
			},
			{ fieldname: "subject", fieldtype: "Data", label: __("Subject") },
			{ fieldname: "content", fieldtype: "Small Text", label: __("Message") },
			{
				fieldname: "attach",
				fieldtype: "Check",
				label: __("Attach the document (PDF)"),
				default: 1,
				hidden: info.can_attach ? 0 : 1,
			},
			{
				fieldname: "unavailable",
				fieldtype: "HTML",
				options: unusable.length
					? `<div style="margin-top:8px"><div style="font-weight:600;margin-bottom:4px">${__(
							"Not available now"
					  )}</div>${reasons}</div>`
					: "",
			},
		],
		primary_action_label: __("Send"),
		primary_action: async (v) => {
			const row = rowOf(v.channel);
			if (row.needs_template && !v.template_id) {
				frappe.throw(__("Choose an approved WhatsApp template."));
			}
			const answer = await frappe.call({
				method: "hadir_erpnext.api.send_through_pairing",
				type: "POST",
				args: {
					doctype: frm.doctype,
					name: frm.docname,
					channel: v.channel,
					template_id: row.needs_template ? v.template_id || "" : "",
					values: v.values || "",
					content: v.content || "",
					subject: row.key === "email" ? v.subject || "" : "",
					attach: info.can_attach && v.attach ? 1 : 0,
				},
			});
			d.hide();
			frappe.show_alert({ message: __("Sent through Hadir Chat"), indicator: "green" });
			frm.reload_doc();
			return answer;
		},
	});
	const refresh = () => {
		const row = rowOf(d.get_value("channel"));
		const templates = templatesOf(row);
		d.set_df_property("template_id", "options", templates);
		d.set_df_property("template_id", "hidden", row.needs_template ? 0 : 1);
		d.set_df_property("values", "hidden", row.needs_template ? 0 : 1);
		d.set_df_property("subject", "hidden", row.key === "email" ? 0 : 1);
		d.set_df_property("content", "hidden", row.needs_template ? 1 : 0);
		d.fields_dict.channel_note.$wrapper.html(
			row.reason_text
				? `<div class="text-muted small">${frappe.utils.escape_html(
						row.reason_text
				  )}</div>`
				: ""
		);
		if (templates.length) d.set_value("template_id", templates[0].value);
	};
	d.show();
	refresh();
	if (!usable.length) d.get_primary_btn().prop("disabled", true);
};

const hadirSendWithKey = async (frm) => {
	const phone =
		(
			await frappe.call("hadir_erpnext.api.default_phone", {
				doctype: frm.doctype,
				name: frm.docname,
			})
		).message || "";
	const d = new frappe.ui.Dialog({
		title: __("Send WhatsApp"),
		fields: [
			{
				fieldname: "phone",
				fieldtype: "Data",
				label: __("The customer's number"),
				default: phone,
				read_only: 1,
			},
			{ fieldname: "text", fieldtype: "Small Text", label: __("Message") },
			{
				fieldname: "template_name",
				fieldtype: "Data",
				label: __("Or a WhatsApp template name"),
			},
			{
				fieldname: "template_language",
				fieldtype: "Data",
				label: __("Template language"),
				default: "ar",
			},
			{
				fieldname: "template_params",
				fieldtype: "Code",
				label: __("Template values (JSON)"),
				default: "{}",
			},
		],
		primary_action_label: __("Send"),
		primary_action: async (values) => {
			const { phone: _ignored, ...rest } = values;
			await frappe.call({
				method: "hadir_erpnext.api.send_message",
				type: "POST",
				args: { doctype: frm.doctype, name: frm.docname, ...rest },
			});
			d.hide();
			frappe.show_alert({ message: __("Sent through Hadir Chat"), indicator: "green" });
			frm.reload_doc();
		},
	});
	d.show();
};

// Contract v4.2: only confirmed customer documents (submitted; a quotation still open; a received customer payment).
const hadirIsCustomerDocument = (frm) => {
	const d = frm.doc;
	if (["Customer", "Lead"].includes(frm.doctype)) return true;
	if (d.docstatus !== 1) return false;
	if (frm.doctype === "Quotation") return !["Lost", "Cancelled", "Expired"].includes(d.status);
	if (frm.doctype === "Payment Entry")
		return d.payment_type === "Receive" && d.party_type === "Customer";
	return true;
};

const hadirWhatsapp = (frm) => {
	if (
		frm.is_new() ||
		!hadirIsCustomerDocument(frm) ||
		!(frappe.user.has_role("Hadir Send WhatsApp") || frappe.user.has_role("System Manager"))
	)
		return;
	frm.add_custom_button(__("Send message"), async () => {
		const info =
			(
				await frappe.call({
					method: "hadir_erpnext.api.send_channels",
					type: "GET",
					args: { doctype: frm.doctype, name: frm.doc.name },
				})
			).message || {};
		if (info.paired) return hadirSendThroughPairing(frm, info);
		return hadirSendWithKey(frm);
	});
};

[
	"Customer",
	"Quotation",
	"Sales Order",
	"Sales Invoice",
	"Delivery Note",
	"Payment Entry",
	"Lead",
	"POS Invoice",
].forEach((doctype) => frappe.ui.form.on(doctype, { refresh: hadirWhatsapp }));
