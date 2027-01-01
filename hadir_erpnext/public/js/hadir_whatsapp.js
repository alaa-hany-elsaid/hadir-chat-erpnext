// «WhatsApp» on the customer, quotation, sales order, invoice, delivery note, payment, lead and POS invoice.
// Connected with the code (contract R10): the channels and approved templates come from Hadir Chat, Hadir uses the
// customer's open conversation or opens one, reads the phone from the record's own contact and attaches the record's
// PDF from ERPNext's own print format. Connected without the code: the previous way (a pasted access key).
const HADIR_DOC_DOCTYPES = [
	"Sales Invoice",
	"Sales Order",
	"Quotation",
	"Delivery Note",
	"POS Invoice",
];

const hadirSendThroughPairing = (frm, options, to) => {
	const d = new frappe.ui.Dialog({
		title: __("Send WhatsApp"),
		fields: [
			{
				fieldname: "to_name",
				fieldtype: "Data",
				label: __("Send to"),
				read_only: 1,
				default: (to && to.name) || "",
			},
			{
				fieldname: "to_phone",
				fieldtype: "Data",
				label: __("The customer's WhatsApp number"),
				read_only: 1,
				default: (to && to.phone) || "",
			},
			{
				fieldname: "option",
				fieldtype: "Select",
				label: __("Send"),
				options: options,
				reqd: 1,
				default: options.length
					? options[0].value !== undefined
						? options[0].value
						: options[0]
					: "",
			},
			{
				fieldname: "content",
				fieldtype: "Small Text",
				label: __("Message"),
				description: __("Within 24 hours of the customer's last message."),
				depends_on: "eval:(doc.option||'').endsWith('|')",
			},
			{
				fieldname: "values",
				fieldtype: "Small Text",
				label: __("Values"),
				description: __("One per line, in order: {{1}}, {{2}}, ..."),
				depends_on: "eval:doc.option && !(doc.option||'').endsWith('|')",
			},
			{
				fieldname: "attach",
				fieldtype: "Check",
				label: __("Attach the document (PDF)"),
				default: 1,
				hidden: HADIR_DOC_DOCTYPES.includes(frm.doctype) ? 0 : 1,
			},
		],
		primary_action_label: __("Send"),
		primary_action: async (v) => {
			await frappe.call({
				method: "hadir_erpnext.api.send_through_pairing",
				type: "POST",
				args: {
					doctype: frm.doctype,
					name: frm.docname,
					option: v.option,
					values: v.values || "",
					content: v.content || "",
					attach: HADIR_DOC_DOCTYPES.includes(frm.doctype) && v.attach ? 1 : 0,
				},
			});
			d.hide();
			frappe.show_alert({ message: __("Sent through Hadir Chat"), indicator: "green" });
			frm.reload_doc();
		},
	});
	d.show();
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
	frm.add_custom_button(__("WhatsApp"), async () => {
		const opts =
			(await frappe.call({ method: "hadir_erpnext.api.send_options", type: "GET" }))
				.message || {};
		if (opts.paired) {
			const to =
				(
					await frappe.call({
						method: "hadir_erpnext.api.send_recipient",
						type: "GET",
						args: { doctype: frm.doctype, name: frm.doc.name },
					})
				).message || {};
			return hadirSendThroughPairing(frm, opts.options || [], to);
		}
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
