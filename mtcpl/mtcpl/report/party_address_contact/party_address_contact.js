frappe.query_reports["Party Address Contact"] = {
	filters: [
		{
			fieldname: "party_type",
			label: __("Party Type"),
			fieldtype: "Select",
			options: ["Customer", "Supplier"],
			default: "Customer",
			reqd: 1,
			on_change: () => {
				frappe.query_report.set_filter_value("party", "");
				frappe.query_report.refresh();
			},
		},
		{
			fieldname: "party",
			label: __("Party"),
			fieldtype: "Dynamic Link",
			get_options: () => frappe.query_report.get_filter_value("party_type"),
		},
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: ["All", "Enabled", "Disabled"],
			default: "Enabled",
		},
	],
};
