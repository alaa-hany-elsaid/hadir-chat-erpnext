// hadir: one date format for Hadir Chat in ERPNext, the same the Odoo module shows: dd/mm/yyyy hh:mm, no seconds.
// zone "user" (conversations) or "system" (the merchant's, e.g. a link's end). Callers isolate it left-to-right.
window.hadirTime = (iso, zone, dateOnly) => {
	if (!iso) return "";
	const tz =
		(frappe.boot.time_zone && frappe.boot.time_zone[zone || "user"]) ||
		frappe.boot.time_zone.system ||
		"UTC";
	const m = moment.tz ? moment.tz(iso, tz) : moment(iso);
	return m.isValid() ? m.format(dateOnly ? "DD/MM/YYYY" : "DD/MM/YYYY HH:mm") : String(iso);
};
