/* global hadirTime */
// «Hadir conversations» on the Customer, Quotation, Sales Order and Sales Invoice: the customer's conversations in Hadir
// Chat, both ways, and a reply from here (owner item 6).
const hadirConversations = (frm) => {
	if (frm.is_new()) return;
	frm.add_custom_button(__("Hadir conversations"), async () => {
		const threads =
			(
				await frappe.call({
					method: "hadir_erpnext.conversations.threads",
					type: "GET",
					args: { doctype: frm.doctype, name: frm.docname },
				})
			).message || [];
		const d = new frappe.ui.Dialog({
			title: __("Hadir conversations"),
			size: "large",
			fields: [
				{
					fieldname: "thread",
					fieldtype: "Select",
					label: __("Conversation"),
					options: threads.map((t) => ({
						value: String(t.conversation_id),
						label: [
							__("Conversation {0}", [t.conversation_id]),
							(t.inbox && t.inbox.name) || "",
							{
								open: __("Open"),
								pending: __("Waiting"),
								snoozed: __("Snoozed"),
								resolved: __("Resolved"),
							}[t.status] || "",
							t.unread ? __("{0} unread", [t.unread]) : "",
						]
							.filter(Boolean)
							.join(" · "),
					})),
				},
				{ fieldname: "messages", fieldtype: "HTML" },
				{ fieldname: "reply", fieldtype: "Small Text", label: __("Reply") },
				{ fieldname: "private", fieldtype: "Check", label: __("Private note") },
			],
			primary_action_label: __("Send"),
			primary_action: async (v) => {
				if (!v.thread) return frappe.msgprint(__("Pick a conversation first."));
				await frappe.call({
					method: "hadir_erpnext.conversations.reply",
					type: "POST",
					args: {
						doctype: frm.doctype,
						name: frm.docname,
						conversation_id: v.thread,
						content: v.reply,
						private: v.private ? 1 : 0,
					},
				});
				d.set_value("reply", "");
				show(v.thread);
			},
		});
		const esc = frappe.utils.escape_html;
		const show = async (id) => {
			if (!id) {
				d.fields_dict.messages.$wrapper.html(
					`<p>${__("No Hadir Chat conversation with this customer yet.")}</p>`
				);
				return;
			}
			const r =
				(
					await frappe.call({
						method: "hadir_erpnext.conversations.messages",
						type: "GET",
						args: { doctype: frm.doctype, name: frm.docname, conversation_id: id },
					})
				).message || {};
			const rows = (r.messages || [])
				.slice()
				.reverse()
				.map((m) => {
					const end = m.direction !== "in";
					const files = (m.attachments || [])
						.filter((a) => String(a.url || "").startsWith("https://"))
						.map(
							(a) =>
								`<br><a href="${esc(a.url)}" target="_blank" rel="noopener">${esc(
									a.name || ""
								)}</a>`
						)
						.join("");
					return `<div style="text-align:${
						end ? "end" : "start"
					};margin:6px 0"><div style="display:inline-block;max-width:80%;border:1px solid ${
						m.direction === "in"
							? "#e3e0da"
							: m.direction === "note"
							? "#F1971F"
							: "#0B7A70"
					};border-radius:10px;padding:6px 10px;text-align:start"><small><bdi>${esc(
						(m.sender && m.sender.name) || ""
					)}</bdi> · ${`<bdi dir="ltr">${esc(
						hadirTime(m.created_at, "user")
					)}</bdi>`}</small><div dir="auto">${esc(m.content || "").replace(
						/\n/g,
						"<br>"
					)}${files}</div></div></div>`;
				});
			d.fields_dict.messages.$wrapper.html(
				rows.join("") || `<p>${__("No messages yet.")}</p>`
			);
		};
		d.fields_dict.thread.$input &&
			d.fields_dict.thread.$input.on("change", () => show(d.get_value("thread")));
		d.show();
		if (threads.length) {
			d.set_value("thread", String(threads[0].conversation_id));
			show(String(threads[0].conversation_id));
		} else {
			show(null);
		}
	});
};

["Customer", "Quotation", "Sales Order", "Sales Invoice"].forEach((doctype) =>
	frappe.ui.form.on(doctype, { refresh: hadirConversations })
);
