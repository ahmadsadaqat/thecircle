frappe.query_reports["Therapist Daily Performance"] = {
	filters: [
		{
			fieldname: "from_date",
			label: "From date",
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.month_start(),
		},
		{
			fieldname: "to_date",
			label: "To date",
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.month_end(),
		},
		{ fieldname: "therapist", label: "Therapist", fieldtype: "Link", options: "Employee" },
		{ fieldname: "branch", label: "Branch", fieldtype: "Link", options: "Branch" },
		{ fieldname: "therapy_type", label: "Therapy type", fieldtype: "Link", options: "Therapy Type" },
		{
			fieldname: "period",
			label: "Summary",
			fieldtype: "Select",
			options: "Daily\nMonthly",
			default: "Daily",
		},
	],
};
