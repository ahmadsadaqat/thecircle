(() => {
	const manager = () => frappe.user.has_role(["Care Manager", "Care Coordinator"]);
	const calc = (frm) => {
		const d = frm.doc;
		if (d.start_time && d.duration)
			frm.set_value(
				"end_time",
				moment(d.start_time, "HH:mm:ss").add(d.duration, "minutes").format("HH:mm:ss"),
			);
	};
	async function options(frm) {
		const { branch, therapy_type } = frm.doc;
		if (!branch || !therapy_type || !manager()) return;
		const choices = await frappe.xcall("care_module.api.options", { branch, therapy_type });
		if (frm.doc.branch === branch && frm.doc.therapy_type === therapy_type) frm.care_choices = choices;
	}
	const query = (frm, key) => () => ({
		filters: { name: ["in", frm.care_choices?.[key] || ["__none__"]] },
	});
	const field = (fieldname, label, fieldtype, def, opts) => ({
		fieldname,
		label: __(label),
		fieldtype,
		default: def,
		options: opts,
		reqd: 1,
	});
	frappe.ui.form.on("Therapy Schedule", {
		setup(frm) {
			frm.set_query("therapist", query(frm, "therapists"));
			frm.set_query("therapy_room", query(frm, "rooms"));
			frm.set_query("child", () => ({ filters: { branch: frm.doc.branch, status: "Active" } }));
			frm.set_query("child", "participants", () => ({
				filters: { branch: frm.doc.branch, status: "Active" },
			}));
		},
		branch: options,
		async therapy_type(frm) {
			if (!frm.doc.therapy_type || !frm.is_new()) return;
			const { message: v } = await frappe.db.get_value("Therapy Type", frm.doc.therapy_type, [
				"duration",
				"delivery_mode",
			]);
			await frm.set_value(v);
			calc(frm);
			await options(frm);
			frm.toggle_display("participants", v.delivery_mode === "Group");
		},
		start_time: calc,
		refresh(frm) {
			const d = frm.doc,
				name = d.name,
				open = d.status === "Scheduled",
				manage = manager();
			const kids = [d.child, ...(d.participants || []).map((p) => p.child)];
			const newForChild = (doctype, props) => {
				const create = (child) => frappe.new_doc(doctype, { ...props, child });
				if (kids.length === 1) return create(d.child);
				frappe.prompt([field("child", "Child", "Select", d.child, kids.join("\n"))], (v) =>
					create(v.child),
				);
			};
			options(frm);
			frm.toggle_display("participants", d.delivery_mode === "Group");
			frm.toggle_enable(
				["child", "branch", "therapy_type", "participants", "session_date", "start_time"],
				frm.is_new() && manage,
			);
			frm.toggle_enable(["therapist", "therapy_room", "remarks"], manage && open);
			frm.toggle_enable("status", false);
			frm.toggle_enable("reason", manage && open);
			if (frm.is_new()) return;
			if (!open) frm.disable_save();
			else frm.enable_save();
			function mark(status, reason) {
				frm.set_value({ status, reason: reason || d.reason }).then(() => frm.save());
			}
			if (open) {
				frm.add_custom_button(__("Complete"), () =>
					frappe.confirm(__("Record completion?"), () => mark("Completed")),
				);
				for (const label of manage ? ["Child Absent", "Cancelled"] : ["Child Absent"])
					frm.add_custom_button(__(label), () =>
						frappe.prompt([field("why", "Reason", "Small Text")], (v) => mark(label, v.why)),
					);
				if (manage) {
					frm.add_custom_button(__("Substitute"), () =>
						frappe.prompt(
							[
								{
									...field("therapist", "Therapist", "Link", null, "Employee"),
									get_query: query(frm, "therapists"),
								},
								field("reason", "Reason", "Small Text"),
							],
							(v) => frm.set_value(v).then(() => frm.save()),
							__("Assign substitute"),
						),
					);
					frm.add_custom_button(__("Reschedule"), () =>
						frappe.prompt(
							[
								field("date", "New date", "Date", d.session_date),
								field("start_time", "New start", "Time", d.start_time),
								{
									...field("therapist", "Therapist", "Link", d.therapist, "Employee"),
									get_query: query(frm, "therapists"),
								},
								{
									...field("room", "Room", "Link", d.therapy_room, "Therapy Room"),
									get_query: query(frm, "rooms"),
								},
								field("reason", "Reason", "Small Text"),
							],
							async (v) => {
								const next = await frappe.xcall("care_module.actions.reschedule", {
									name,
									...v,
								});
								frappe.set_route("Form", "Therapy Schedule", next);
							},
							__("Reschedule"),
						),
					);
					if (d.session_type === "Regular")
						frm.add_custom_button(__("Repeat Schedule"), () => {
							const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
							frappe.prompt(
								[
									field("start", "From", "Date", d.session_date),
									field(
										"end",
										"Through",
										"Date",
										frappe.datetime.add_days(d.session_date, 7),
									),
									...days.map((label, i) => ({
										fieldtype: "Check",
										label,
										fieldname: "day" + i,
										default: moment(d.session_date).isoWeekday() === i + 1 ? 1 : 0,
									})),
								],
								async (v) => {
									const ids = await frappe.xcall("care_module.actions.repeat", {
										name,
										start: v.start,
										end: v.end,
										weekdays: days.filter((x, i) => v["day" + i]),
									});
									frappe.msgprint(__("{0} dated sessions created.", [ids.length]));
								},
								__("Repeat Schedule"),
							);
						});
				}
			}
			if (manage && d.status === "Child Absent" && d.session_type === "Regular")
				frm.add_custom_button(__("Request makeup"), () =>
					newForChild("Makeup Session", { original_schedule: name, reason: d.reason }),
				);
			if (d.status === "Completed" && frappe.user.has_role(["Care Manager", "Therapist"]))
				frm.add_custom_button(__("Progress note"), () =>
					newForChild("Session Progress Note", { schedule: name }),
				);
		},
	});
})();
