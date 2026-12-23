from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	create_custom_fields(
		{
			"Compensatory Leave Request": [
				{
					"fieldname": "custom_expiry_date",
					"label": "Expiry Date",
					"fieldtype": "Date",
					"insert_after": "leave_type",
					"read_only": 1,
					"no_copy": 1,
					"description": "Last day this Compensatory Off can be used (set from MTCPL Settings)",
				}
			]
		}
	)
