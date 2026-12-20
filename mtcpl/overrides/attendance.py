import frappe
from hrms.hr.doctype.attendance.attendance import Attendance

SHORT_LEAVE = "Short Leave"


class CustomAttendance(Attendance):
	def check_leave_record(self):
		"""HRMS marks an attendance On Leave when any approved leave covers the date. A Short Leave
		only credits hours to a day the employee works, so it must not do that."""
		if self.has_only_short_leave():
			return

		super().check_leave_record()

	def has_only_short_leave(self):
		leave_types = frappe.get_all(
			"Leave Application",
			filters={
				"employee": self.employee,
				"from_date": ("<=", self.attendance_date),
				"to_date": (">=", self.attendance_date),
				"status": "Approved",
				"docstatus": 1,
			},
			pluck="leave_type",
		)
		return bool(leave_types) and all(leave_type == SHORT_LEAVE for leave_type in leave_types)
