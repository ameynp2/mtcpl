"""Compensatory Off expiry tests. Database access is patched; nothing is written."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
from frappe.utils import add_days, getdate

from mtcpl.overrides import compensatory_leave_request as cl
from mtcpl.overrides.compensatory_leave_request import CustomCompensatoryLeaveRequest, get_comp_off_expiry_date

MODULE = "mtcpl.overrides.compensatory_leave_request"


def sundays(employee, start, end):
	day, result = getdate(start), []
	while day <= getdate(end):
		if day.weekday() == 6:
			result.append(str(day))
		day = add_days(day, 1)
	return result


class TestExpiryDate(unittest.TestCase):
	def test_calendar_days(self):
		self.assertEqual(get_comp_off_expiry_date("E", "2026-12-20", 10, False), getdate("2026-12-30"))

	def test_holidays_are_skipped_when_excluded(self):
		# worked Fri 18 Dec: Sat 19 counts, Sun 20 is skipped, then Mon 21 .. Thu 24
		with patch(f"{MODULE}.get_holiday_dates_for_employee", side_effect=sundays):
			self.assertEqual(get_comp_off_expiry_date("E", "2026-12-18", 5, True), getdate("2026-12-24"))

	def test_long_runs_of_holidays_do_not_stop_the_count(self):
		every_day = lambda employee, start, end: [  # noqa
			str(add_days(start, i)) for i in range((getdate(end) - getdate(start)).days + 1)
		]
		calls = []

		def holidays(employee, start, end):
			calls.append(start)
			return every_day(employee, start, end) if len(calls) == 1 else []

		with patch(f"{MODULE}.get_holiday_dates_for_employee", side_effect=holidays):
			expiry = get_comp_off_expiry_date("E", "2026-12-18", 3, True)
		self.assertEqual(expiry, getdate(add_days("2026-12-18", cl.HOLIDAY_LOOKAHEAD_CHUNK + 3)))
		self.assertEqual(len(calls), 2)


class TestSettingsValidation(unittest.TestCase):
	def settings(self, days, exclude=1):
		doc = frappe.new_doc("MTCPL Settings")
		doc.comp_off_expiry_days, doc.comp_off_exclude_holidays = days, exclude
		return doc

	def test_invalid_values_are_refused(self):
		for days in (-1, 1):
			with self.assertRaises(frappe.ValidationError):
				self.settings(days).validate()

	def test_zero_turns_the_holiday_option_off(self):
		doc = self.settings(0)
		doc.validate()
		self.assertEqual(doc.comp_off_exclude_holidays, 0)

	def test_valid_value_keeps_the_option(self):
		doc = self.settings(30)
		doc.validate()
		self.assertEqual(doc.comp_off_exclude_holidays, 1)


class TestSubmitAndCancel(unittest.TestCase):
	def request(self, expiry="2026-12-30", half_day=0):
		doc = frappe.new_doc("Compensatory Leave Request")
		doc.update(
			{
				"employee": "EMP-TEST",
				"work_from_date": "2026-12-20",
				"work_end_date": "2026-12-20",
				"half_day": half_day,
				"half_day_date": "2026-12-20" if half_day else None,
				"custom_expiry_date": expiry,
				"leave_allocation": "ALLOC-1",
			}
		)
		doc.db_set = MagicMock()
		return doc

	def allocation(self):
		return SimpleNamespace(
			name="ALLOC-1",
			new_leaves_allocated=1,
			total_leaves_allocated=2,
			to_date=getdate("2026-12-31"),
			validate=MagicMock(),
			db_set=MagicMock(),
		)

	def test_without_expiry_the_standard_flow_runs(self):
		doc = self.request(expiry=None)
		with patch(f"{MODULE}.CompensatoryLeaveRequest.on_submit") as standard:
			doc.on_submit()
		standard.assert_called_once()

	def test_added_to_existing_allocation_with_own_expiry(self):
		doc, allocation = self.request(), self.allocation()
		with (
			patch.object(CustomCompensatoryLeaveRequest, "get_existing_allocation", return_value=allocation),
			patch(f"{MODULE}.create_additional_leave_ledger_entry") as ledger,
		):
			doc.on_submit()
		ledger.assert_called_once_with(allocation, 1, add_days("2026-12-20", 1))
		self.assertEqual(allocation.to_date, getdate("2026-12-30"))
		doc.db_set.assert_called_once_with("leave_allocation", "ALLOC-1")

	def test_new_allocation_ends_on_the_expiry_not_the_leave_period(self):
		doc = self.request()
		allocation = self.allocation()
		with (
			patch.object(CustomCompensatoryLeaveRequest, "get_existing_allocation", return_value=None),
			patch.object(CustomCompensatoryLeaveRequest, "create_expiring_allocation", return_value=allocation) as create,
		):
			doc.on_submit()
		create.assert_called_once_with(add_days("2026-12-20", 1), getdate("2026-12-30"), 1)

	def test_half_day_counts_half(self):
		self.assertEqual(self.request(half_day=1).get_days(), 0.5)

	def test_cancel_reverses_with_the_same_end_date(self):
		doc, allocation = self.request(), self.allocation()
		with (
			patch(f"{MODULE}.frappe.get_doc", return_value=allocation),
			patch(f"{MODULE}.create_additional_leave_ledger_entry") as ledger,
		):
			doc.on_cancel()
		ledger.assert_called_once_with(allocation, -1, add_days("2026-12-20", 1))
		self.assertEqual(allocation.to_date, getdate("2026-12-30"))
		self.assertEqual(allocation.new_leaves_allocated, 0)

	def test_cancel_without_expiry_uses_the_standard_flow(self):
		doc = self.request(expiry=None)
		with patch(f"{MODULE}.CompensatoryLeaveRequest.on_cancel") as standard:
			doc.on_cancel()
		standard.assert_called_once()
