import unittest
from unittest.mock import patch

import frappe

from mtcpl.overrides.attendance_request import CustomAttendanceRequest


class TestAttendanceRequestMessage(unittest.TestCase):
	def request(self):
		doc = frappe.new_doc("Attendance Request")
		doc.update({"employee": "EMP-TEST", "from_date": "2026-12-20", "to_date": "2026-12-20"})
		return doc

	def check(self, warnings):
		with patch.object(CustomAttendanceRequest, "get_attendance_warnings", return_value=warnings):
			self.request().validate_no_attendance_to_create()

	def test_nothing_to_create_gives_a_readable_error_not_a_crash(self):
		with self.assertRaises(frappe.ValidationError) as ctx:
			self.check([{"date": "2026-12-20", "reason": "On Holiday", "action": "Skip"}])
		self.assertIn("2026", str(ctx.exception))

	def test_requests_that_create_or_overwrite_attendance_pass(self):
		self.check([])
		self.check([{"date": "2026-12-20", "reason": "Attendance exists", "action": "Overwrite"}])
