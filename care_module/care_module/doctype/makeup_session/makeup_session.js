frappe.ui.form.on("Makeup Session", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.disable_save();
		const { name, status, original_schedule, therapy_type, original_therapist } = frm.doc;
		frm.toggle_enable(["original_schedule", "child", "reason"], false);
		for (const decision of status === "Pending"
			? ["Approved", "Rejected", "Expired"]
			: status === "Approved"
				? ["Expired"]
				: [])
			frm.add_custom_button(
				__({ Approved: "Approve", Rejected: "Reject", Expired: "Expire" }[decision]),
				() =>
					frappe.confirm(__("Set status to {0}?", [decision]), async () => {
						await frappe.xcall("care_module.actions.decide", { name, decision });
						frm.reload_doc();
					}),
			);
		if (status === "Approved") {
			const schedule = async () => {
				const {
					message: { branch },
				} = await frappe.db.get_value("Therapy Schedule", original_schedule, "branch");
				const choices = await frappe.xcall("care_module.api.options", { branch, therapy_type });
				frappe.prompt(
					[
						{
							fieldname: "date",
							fieldtype: "Date",
							label: __("Date"),
							reqd: 1,
							default: frappe.datetime.get_today(),
						},
						{ fieldname: "start_time", fieldtype: "Time", label: __("Start"), reqd: 1 },
						{
							fieldname: "therapist",
							fieldtype: "Link",
							options: "Employee",
							label: __("Therapist"),
							reqd: 1,
							default: original_therapist,
							get_query: () => ({ filters: { name: ["in", choices.therapists] } }),
						},
						{
							fieldname: "room",
							fieldtype: "Link",
							options: "Therapy Room",
							label: __("Room"),
							reqd: 1,
							get_query: () => ({ filters: { name: ["in", choices.rooms] } }),
						},
					],
					async (v) => {
						const next = await frappe.xcall("care_module.actions.replace", { name, ...v });
						frappe.set_route("Form", "Therapy Schedule", next);
					},
					__("Schedule makeup"),
				);
			};
			frm.add_custom_button(__("Schedule makeup"), schedule);
			if (window.care_module?.schedule_now === name) {
				care_module.schedule_now = null;
				schedule();
			}
		}
	},
});
