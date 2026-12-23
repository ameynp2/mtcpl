"""HR Dashboard tests. Database reads are patched; nothing is written."""

import unittest
from unittest.mock import patch

import frappe

from mtcpl.api import hr_dashboard as hd


class TestHRAccess(unittest.TestCase):
	def test_only_hr_manager_and_system_manager_have_access(self):
		for roles, allowed in (
			(["HR Manager"], True),
			(["System Manager"], True),
			(["Employee"], False),
			(["HR User", "Employee"], False),
		):
			with patch.object(frappe, "get_roles", return_value=roles):
				self.assertEqual(hd.is_hr_user("x@example.com"), allowed, roles)

	def test_api_refuses_other_users(self):
		with patch.object(frappe, "get_roles", return_value=["Employee"]):
			for call in (
				lambda: hd.get_day_overview(),
				lambda: hd.get_range_summary("2026-12-01", "2026-12-05"),
				lambda: hd.get_leave_overview(),
				lambda: hd.get_checkins(),
			):
				with self.assertRaises(frappe.PermissionError):
					call()

	def test_period_limits(self):
		with patch.object(frappe, "get_roles", return_value=["HR Manager"]):
			with self.assertRaises(frappe.ValidationError):
				hd.get_range_summary("2026-12-10", "2026-12-01")
			with self.assertRaises(frappe.ValidationError):
				hd.get_range_summary("2026-01-01", "2026-12-31")
