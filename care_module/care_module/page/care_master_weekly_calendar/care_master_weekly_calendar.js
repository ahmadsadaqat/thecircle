frappe.pages["care-master-weekly-calendar"].on_page_load = (wrapper) => {
	frappe.require(["/assets/care_module/js/rosters.js", "/assets/care_module/css/rosters.css"], () =>
		care_module.roster(wrapper, "Master Weekly Calendar"),
	);
};
frappe.pages["care-master-weekly-calendar"].on_page_show = (wrapper) => wrapper.refresh_care?.();
