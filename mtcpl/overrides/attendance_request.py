import frappe
from frappe import _
from frappe.utils import date_diff, format_date
from hrms.hr.doctype.attendance_request.attendance_request import AttendanceRequest


class CustomAttendanceRequest(AttendanceRequest):
	def validate_no_attendance_to_create(self):
		"""HRMS passes a list to msgprint(as_table=True), which this Frappe version cannot handle:
		the user gets a TypeError instead of the reason. Show the same table as HTML."""
		warnings = self.get_attendance_warnings()
		if len(warnings) != date_diff(self.to_date, self.from_date) + 1 or any(
			warning["action"] == "Overwrite" for warning in warnings
		):
			return

		rows = "".join(
			"<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
				frappe.utils.escape_html(format_date(warning["date"])),
				frappe.utils.escape_html(_(warning["reason"])),
				frappe.utils.escape_html(_(warning["action"])),
			)
			for warning in warnings
		)
		header = "".join(f"<th>{frappe.utils.escape_html(label)}</th>" for label in (_("Date"), _("Reason"), _("Action")))
		frappe.throw(
			f'<table class="table table-bordered"><thead><tr>{header}</tr></thead><tbody>{rows}</tbody></table>',
			title=_("No attendance records to create due to following reasons"),
		)
