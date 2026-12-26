frappe.pages["care-makeup-roster"].on_page_load = (wrapper) => {
	frappe.require(["/assets/care_module/js/rosters.js", "/assets/care_module/css/rosters.css"], () =>
		care_module.roster(wrapper, "Makeup Roster"),
	);
};
frappe.pages["care-makeup-roster"].on_page_show = (wrapper) => wrapper.refresh_care?.();
