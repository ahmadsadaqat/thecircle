frappe.ui.form.on("Session Progress Note", {
	setup(frm) {
		frm.set_query("schedule", () => ({ filters: { status: "Completed" } }));
	},
	async schedule(frm) {
		if (!frm.doc.schedule || !frm.is_new()) return;
		const { message: v } = await frappe.db.get_value("Therapy Schedule", frm.doc.schedule, [
			"child",
			"therapy_type",
			"therapist",
			"session_date",
		]);
		if (frm.doc.child) delete v.child;
		await frm.set_value(v);
	},
});
