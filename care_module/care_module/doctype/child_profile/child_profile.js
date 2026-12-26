frappe.ui.form.on("Child Profile", {
	date_of_birth(frm) {
		if (frm.doc.date_of_birth) frm.set_value("age", moment().diff(frm.doc.date_of_birth, "years"));
	},
	refresh(frm) {
		if (frm.is_new()) return;
		const child = frm.doc.name;
		const go = (...route) => {
			frappe.route_options = { child };
			frappe.set_route(...route);
		};
		frm.add_custom_button(__("Child Roster"), () => go("care-child-roster"));
		frm.add_custom_button(__("Therapy Schedule"), () => go("List", "Therapy Schedule"));
		if (frappe.user.has_role(["Care Manager", "Care Coordinator"]))
			frm.add_custom_button(__("Makeup Sessions"), () => go("List", "Makeup Session"));
		const area = frm.fields_dict.previous_notes.$wrapper.empty();
		if (frappe.user.has_role(["Care Manager", "Therapist"])) {
			frm.add_custom_button(__("Progress Notes"), () => go("List", "Session Progress Note"));
			frappe.xcall("care_module.api.history", { child }).then((rows) => {
				if (frm.doc.name !== child || !rows.length) return;
				$("<h5>").text(__("Previous progress notes")).appendTo(area);
				for (const row of rows)
					$("<button class='btn btn-default btn-sm mb-2 d-block'>")
						.text([row.session_date, row.therapy_type, row.progress_assessment].join(" · "))
						.on("click", () => frappe.set_route("Form", "Session Progress Note", row.name))
						.appendTo(area);
			});
		}
	},
});
