/* global hadirTime */
// «Link to accept» on a quotation and «Payment link» on an invoice (owner item 8): made and signed by Hadir Chat; staff
// send it with the WhatsApp button.
const hadirLink = (frm) => {
	if (frm.is_new() || frm.doc.docstatus !== 1) return;
	if (!(frappe.user.has_role("Hadir Send WhatsApp") || frappe.user.has_role("System Manager")))
		return;
	const isQuote = frm.doctype === "Quotation";
	if (isQuote && !["Open", "Replied"].includes(frm.doc.status)) return;
	if (!isQuote && !(frm.doc.outstanding_amount > 0)) return;
	frm.add_custom_button(isQuote ? __("Link to accept") : __("Payment link"), async () => {
		const r =
			(
				await frappe.call({
					method: "hadir_erpnext.api.customer_link",
					type: "POST",
					args: { doctype: frm.doctype, name: frm.docname },
				})
			).message || {};
		const esc = frappe.utils.escape_html;
		const d = new frappe.ui.Dialog({
			title: isQuote
				? __("Link for the customer to accept the quotation")
				: __("Link for the customer to pay"),
			fields: [
				{
					fieldname: "info",
					fieldtype: "HTML",
					options: `<p><a href="${esc(
						r.url || ""
					)}" target="_blank" rel="noopener">${esc(
						r.url || ""
					)}</a></p><p class="text-muted">${__(
						"Valid until the end of {0}. Send it with the WhatsApp button.",
						[`<bdi dir="ltr">${esc(hadirTime(r.expires_at, "system", true))}</bdi>`]
					)}</p>`,
				},
			],
			primary_action_label: __("Copy"),
			primary_action: () => {
				frappe.utils.copy_to_clipboard(r.url || "");
				d.hide();
			},
		});
		d.show();
	});
};
["Quotation", "Sales Invoice"].forEach((doctype) =>
	frappe.ui.form.on(doctype, { refresh: hadirLink })
);
