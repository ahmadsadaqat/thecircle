frappe.ui.form.on("Employee", {
	refresh(frm) {
		if (
			frm.is_new() ||
			!frm.doc.care_is_therapist ||
			!frappe.user.has_role(["Care Manager", "Care Coordinator", "Therapist"])
		)
			return;
		const therapist = frm.doc.name;
		const go = (route, filters) => {
			frappe.route_options = filters;
			frappe.set_route(...route);
		};
		frm.add_custom_button(__("Therapist Roster"), () => go(["care-therapist-roster"], { therapist }));
		frm.add_custom_button(__("Assigned Children"), () =>
			go(["List", "Child Profile"], { "Care Assignment.therapist": therapist }),
		);
		frm.add_custom_button(__("Therapy Schedule"), () => go(["List", "Therapy Schedule"], { therapist }));
		frm.add_custom_button(__("Daily Performance"), () =>
			go(["query-report", "Therapist Daily Performance"], { therapist }),
		);
	},
});
