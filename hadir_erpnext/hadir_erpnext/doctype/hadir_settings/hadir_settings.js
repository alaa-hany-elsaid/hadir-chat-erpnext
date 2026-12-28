// «Hadir Settings»: pair with a HEP-… code, link every employee, or disconnect.
frappe.ui.form.on('Hadir Settings', {
    refresh(frm) {
        if (!frm.doc.paired) {
            frm.add_custom_button(__('Pair'), async () => {
                if (!frm.doc.pairing_code) return frappe.msgprint(__('Paste the pairing code from Hadir Chat first.'));
                const r = await frappe.call({ method: 'hadir_erpnext.api.pair', type: 'POST', args: { code: frm.doc.pairing_code } });
                frappe.show_alert({ message: __('Paired with Hadir Chat: {0}', [(r.message && r.message.name) || '']), indicator: 'green' });
                frm.reload_doc();
            });
            return;
        }
        frm.add_custom_button(__('Link every employee to Hadir'), async () => {
            await frappe.call({ method: 'hadir_erpnext.api.link_every_employee', type: 'POST' });
            frappe.show_alert({ message: __('Employees sent to Hadir Chat'), indicator: 'green' });
        });
        frm.add_custom_button(__('Disconnect'), () => frappe.confirm(__('Disconnect ERPNext from Hadir Chat?'), async () => {
            await frappe.call({ method: 'hadir_erpnext.api.unpair', type: 'POST' });
            frm.reload_doc();
        }));
    },
});
