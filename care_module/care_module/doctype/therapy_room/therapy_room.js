frappe.ui.form.on("Therapy Room", {
	refresh(frm) {
		if (!frm.is_new())
			frm.add_custom_button(__("Room Roster"), () => {
				frappe.route_options = { therapy_room: frm.doc.name };
				frappe.set_route("care-room-roster");
			});
	},
});
