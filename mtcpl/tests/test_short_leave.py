"""Short Leave tests. They patch every database read and write nothing, so they are safe to run
against any site (`bench --site <site> console`, then run this module with unittest)."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import frappe

from mtcpl.overrides import leave_application as la
from mtcpl.overrides.attendance import CustomAttendance

LA = "mtcpl.overrides.leave_application"


def short_leave(hours, **kwargs):
	doc = frappe.new_doc("Leave Application")
	doc.update(
		{
			"employee": "EMP-TEST",
			"leave_type": "Short Leave",
			"from_date": "2026-12-18",
			"to_date": "2026-12-18",
			"custom_short_leave_hours": hours,
		}
	)
	doc.update(kwargs)
	return doc


class TestShortLeaveValidation(unittest.TestCase):
	def setUp(self):
		patcher = patch(f"{LA}.get_monthly_short_leave_hours", return_value=2)
		patcher.start()
		self.addCleanup(patcher.stop)

	def check(self, hours, used=0, **kwargs):
		with patch.object(frappe.db, "sql", return_value=[[used]]):
			short_leave(hours, **kwargs).validate_short_leave()

	def test_whole_hours_are_accepted(self):
		self.check(1)
		self.check(2)

	def test_fractions_zero_and_negative_are_rejected(self):
		for hours in (0.5, 1.5, 0, -1, None):
			with self.assertRaises(frappe.ValidationError, msg=str(hours)):
				self.check(hours)

	def test_longer_than_monthly_limit_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.check(3)

	def test_monthly_limit_counts_hours_already_applied(self):
		self.check(1, used=1)
		with self.assertRaises(frappe.ValidationError):
			self.check(2, used=1)
		with self.assertRaises(frappe.ValidationError):
			self.check(1, used=2)

	def test_single_day_and_no_half_day(self):
		with self.assertRaises(frappe.ValidationError):
			self.check(1, to_date="2026-12-19")
		with self.assertRaises(frappe.ValidationError):
			self.check(1, half_day=1)

	def test_other_leave_types_are_ignored(self):
		short_leave(0, leave_type="Casual Leave").validate_short_leave()


class TestShortLeaveBalance(unittest.TestCase):
	def check(self, hours, balance, allow_negative=0, **kwargs):
		doc = short_leave(hours, **kwargs)
		with (
			patch(f"{LA}.LeaveApplication.validate_balance_leaves"),
			patch(f"{LA}.get_leave_balance_on", return_value={"leave_balance_for_consumption": balance}),
			patch.object(frappe.db, "get_value", return_value=allow_negative),
		):
			doc.validate_balance_leaves()
		return doc

	def test_balance_is_checked_against_hours_not_one_day(self):
		with self.assertRaises(frappe.ValidationError):
			self.check(2, balance=1)

	def test_enough_balance_passes_and_consumes_the_hours(self):
		self.assertEqual(self.check(2, balance=2).total_leave_days, 2)
		self.assertEqual(self.check(1, balance=1).total_leave_days, 1)

	def test_allow_negative_skips_the_error(self):
		self.check(2, balance=1, allow_negative=1)

	def test_rejected_application_is_not_checked(self):
		self.check(2, balance=0, status="Rejected")


class TestStatusForHours(unittest.TestCase):
	def status(self, hours, tolerance_minutes=0, review=True):
		settings = SimpleNamespace(full_day_tolerance_minutes=tolerance_minutes)
		with (
			patch.object(frappe.db, "get_value", return_value=(4, 8)),
			patch("mtcpl.api.attendance_review.get_settings", return_value=settings),
			patch("mtcpl.api.attendance_review.is_review_enabled", return_value=review),
		):
			return la.get_status_for_hours("General", hours)

	def test_thresholds(self):
		self.assertEqual(self.status(8), "Present")
		self.assertEqual(self.status(7.65), "Half Day")
		self.assertEqual(self.status(3.9), "Absent")

	def test_short_leave_hours_credit_the_day(self):
		# 8h worked + 1h short leave is credited by the callers as working_hours + hours
		self.assertEqual(self.status(7 + 1), "Present")

	def test_tolerance_counts_when_review_is_on(self):
		self.assertEqual(self.status(7.65, tolerance_minutes=30), "Present")
		self.assertEqual(self.status(7.65, tolerance_minutes=30, review=False), "Half Day")
		self.assertEqual(self.status(7.4, tolerance_minutes=30), "Half Day")


class TestOverlapRules(unittest.TestCase):
	def leave(self, leave_type, day="2026-12-18", half_day=0):
		return SimpleNamespace(leave_type=leave_type, from_date=day, to_date=day, half_day=half_day)

	def test_short_leave_with_half_day_is_the_only_allowed_pair(self):
		short, half = self.leave("Short Leave"), self.leave("Casual Leave", half_day=1)
		self.assertTrue(la.is_short_leave_half_day_pair(short, half))
		self.assertTrue(la.is_short_leave_half_day_pair(half, short))

	def test_other_pairs_are_not_allowed(self):
		short, full = self.leave("Short Leave"), self.leave("Casual Leave")
		self.assertFalse(la.is_short_leave_half_day_pair(short, full))
		self.assertFalse(la.is_short_leave_half_day_pair(short, self.leave("Short Leave")))
		self.assertFalse(
			la.is_short_leave_half_day_pair(short, self.leave("Casual Leave", "2026-12-19", half_day=1))
		)


class TestAttendanceLeaveCheck(unittest.TestCase):
	def attendance(self, leave_types, status="Present"):
		doc = frappe.new_doc("Attendance")
		doc.update({"employee": "EMP-TEST", "attendance_date": "2026-12-18", "status": status})
		with (
			patch.object(frappe, "get_all", return_value=leave_types),
			patch.object(CustomAttendance.__mro__[1], "check_leave_record") as standard,
		):
			doc.check_leave_record()
		return standard.called

	def test_short_leave_alone_does_not_mark_on_leave(self):
		self.assertFalse(self.attendance(["Short Leave"]))
		self.assertFalse(self.attendance(["Short Leave"], status="Half Day"))

	def test_other_leave_still_goes_through_hrms(self):
		self.assertTrue(self.attendance(["Casual Leave"]))
		self.assertTrue(self.attendance(["Short Leave", "Casual Leave"]))
		self.assertTrue(self.attendance([]))
