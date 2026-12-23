import frappe


def execute():
	# Short Leave is applied in whole hours (1 or 2); the From / To time fields are not used anymore
	for fieldname in ("custom_short_leave_from_time", "custom_short_leave_to_time"):
		name = f"Leave Application-{fieldname}"
		if frappe.db.exists("Custom Field", name):
			frappe.db.set_value("Custom Field", name, {"hidden": 1, "mandatory_depends_on": None})

	name = "Leave Application-custom_short_leave_hours"
	if frappe.db.exists("Custom Field", name):
		frappe.db.set_value(
			"Custom Field",
			name,
			{
				"fieldtype": "Int",
				"read_only": 0,
				"insert_after": "custom_short_leave_section",
				"mandatory_depends_on": 'eval:doc.leave_type=="Short Leave"',
				"description": "Whole hours only (1 or 2)",
			},
		)

	frappe.clear_cache(doctype="Leave Application")
