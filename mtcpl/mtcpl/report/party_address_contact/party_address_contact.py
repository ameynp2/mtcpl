import frappe
from frappe import _

GROUP_FIELD = {"Customer": "customer_group", "Supplier": "supplier_group"}
NAME_FIELD = {"Customer": "customer_name", "Supplier": "supplier_name"}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	party_type = filters.party_type or "Customer"
	if party_type not in NAME_FIELD:
		frappe.throw(_("Party Type must be Customer or Supplier"))
	return get_columns(party_type), get_data(filters, party_type)


def get_columns(party_type):
	return [
		{"label": _(party_type), "fieldname": "party", "fieldtype": "Link", "options": party_type, "width": 140},
		{"label": _("Name"), "fieldname": "party_name", "fieldtype": "Data", "width": 200},
		{"label": _("Group"), "fieldname": "party_group", "fieldtype": "Data", "width": 130},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 80},
		{"label": _("Address"), "fieldname": "address", "fieldtype": "Link", "options": "Address", "width": 140},
		{"label": _("Address Type"), "fieldname": "address_type", "fieldtype": "Data", "width": 100},
		{"label": _("Address Line 1"), "fieldname": "address_line1", "fieldtype": "Data", "width": 200},
		{"label": _("Address Line 2"), "fieldname": "address_line2", "fieldtype": "Data", "width": 160},
		{"label": _("City"), "fieldname": "city", "fieldtype": "Data", "width": 110},
		{"label": _("State"), "fieldname": "state", "fieldtype": "Data", "width": 110},
		{"label": _("Country"), "fieldname": "country", "fieldtype": "Data", "width": 100},
		{"label": _("Pincode"), "fieldname": "pincode", "fieldtype": "Data", "width": 90},
		{"label": _("GSTIN"), "fieldname": "gstin", "fieldtype": "Data", "width": 140},
		{"label": _("Contact"), "fieldname": "contact", "fieldtype": "Link", "options": "Contact", "width": 140},
		{"label": _("Contact Person"), "fieldname": "contact_person", "fieldtype": "Data", "width": 150},
		{"label": _("Designation"), "fieldname": "designation", "fieldtype": "Data", "width": 110},
		{"label": _("Mobile"), "fieldname": "mobile_no", "fieldtype": "Data", "width": 120},
		{"label": _("Phone"), "fieldname": "phone", "fieldtype": "Data", "width": 120},
		{"label": _("Email"), "fieldname": "email_id", "fieldtype": "Data", "width": 190},
	]


def get_data(filters, party_type):
	# party_type is validated against a whitelist above, so it is safe to use as a table name
	conditions = ""
	values = {"party_type": party_type}
	if filters.status == "Enabled":
		conditions += " AND p.disabled = 0"
	elif filters.status == "Disabled":
		conditions += " AND p.disabled = 1"
	if filters.party:
		conditions += " AND p.name = %(party)s"
		values["party"] = filters.party

	return frappe.db.sql(
		f"""
		SELECT
			p.name AS party,
			p.{NAME_FIELD[party_type]} AS party_name,
			p.{GROUP_FIELD[party_type]} AS party_group,
			IF(p.disabled = 1, 'Disabled', 'Enabled') AS status,
			a.name AS address, a.address_type, a.address_line1, a.address_line2,
			a.city, a.state, a.country, a.pincode, a.gstin,
			ct.name AS contact,
			TRIM(CONCAT(IFNULL(ct.first_name, ''), ' ', IFNULL(ct.last_name, ''))) AS contact_person,
			ct.designation, ct.mobile_no, ct.phone, ct.email_id
		FROM `tab{party_type}` p
		LEFT JOIN `tabDynamic Link` dla
			ON dla.link_doctype = %(party_type)s AND dla.link_name = p.name AND dla.parenttype = 'Address'
		LEFT JOIN `tabAddress` a ON a.name = dla.parent
		LEFT JOIN `tabDynamic Link` dlc
			ON dlc.link_doctype = %(party_type)s AND dlc.link_name = p.name AND dlc.parenttype = 'Contact'
		LEFT JOIN `tabContact` ct ON ct.name = dlc.parent
		WHERE 1 = 1 {conditions}
		ORDER BY p.{NAME_FIELD[party_type]}, a.name, ct.name
		""",
		values,
		as_dict=True,
	)
