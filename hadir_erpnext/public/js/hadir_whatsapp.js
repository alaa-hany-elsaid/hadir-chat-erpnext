// «WhatsApp» on the customer, the quotation, the sales order and the invoice: a message or an approved template.
const hadirWhatsapp = (frm) => {
    if (frm.is_new() || !(frappe.user.has_role('Hadir Send WhatsApp') || frappe.user.has_role('System Manager'))) return;
    frm.add_custom_button(__('WhatsApp'), async () => {
        const phone = (await frappe.call('hadir_erpnext.api.default_phone', { doctype: frm.doctype, name: frm.docname })).message || '';
        const d = new frappe.ui.Dialog({
            title: __('Send WhatsApp'),
            fields: [
                { fieldname: 'phone', fieldtype: 'Data', label: __("The customer's number"), default: phone, read_only: 1 },
                { fieldname: 'text', fieldtype: 'Small Text', label: __('Message') },
                { fieldname: 'template_name', fieldtype: 'Data', label: __('Or a WhatsApp template name') },
                { fieldname: 'template_language', fieldtype: 'Data', label: __('Template language'), default: 'ar' },
                { fieldname: 'template_params', fieldtype: 'Code', label: __('Template parameters (JSON)'), default: '{}' },
            ],
            primary_action_label: __('Send'),
            primary_action: async (values) => {
                const { phone: _ignored, ...rest } = values;
                await frappe.call({ method: 'hadir_erpnext.api.send_message', type: 'POST', args: { doctype: frm.doctype, name: frm.docname, ...rest } });
                d.hide();
                frappe.show_alert({ message: __('Sent through Hadir Chat'), indicator: 'green' });
                frm.reload_doc();
            },
        });
        d.show();
    });
};

['Customer', 'Quotation', 'Sales Order', 'Sales Invoice'].forEach((doctype) => frappe.ui.form.on(doctype, { refresh: hadirWhatsapp }));
