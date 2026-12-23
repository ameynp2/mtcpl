import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, getdate
from hrms.hr.doctype.compensatory_leave_request.compensatory_leave_request import (
	CompensatoryLeaveRequest,
)
from hrms.hr.utils import create_additional_leave_ledger_entry, get_holiday_dates_for_employee

# how far past the work date to look for the last expiry day when holidays are skipped
HOLIDAY_LOOKAHEAD_CHUNK = 60


def get_comp_off_settings():
	"""(expiry days, exclude holidays); 0 days means the standard HRMS behaviour."""
	settings = frappe.get_cached_doc("MTCPL Settings")
	days = cint(settings.comp_off_expiry_days)
	return days, bool(days and cint(settings.comp_off_exclude_holidays))


def get_comp_off_expiry_date(employee, work_end_date, days, exclude_holidays):
	"""Last day a Compensatory Off earned on work_end_date can be used.

	The days are counted from the day after the work date. With exclude_holidays only working
	days count, so holidays and weekly offs of the employee do not eat into the period."""
	work_end_date = getdate(work_end_date)
	if not exclude_holidays:
		return add_days(work_end_date, days)

	counted, day, holidays, checked_until = 0, work_end_date, set(), work_end_date
	while counted < days:
		day = add_days(day, 1)
		if day > checked_until:
			window_end = add_days(checked_until, HOLIDAY_LOOKAHEAD_CHUNK)
			holidays |= {
				str(d) for d in get_holiday_dates_for_employee(employee, add_days(checked_until, 1), window_end)
			}
			checked_until = window_end
		if str(day) not in holidays:
			counted += 1
	return day


class CustomCompensatoryLeaveRequest(CompensatoryLeaveRequest):
	def validate(self):
		super().validate()
		self.set_expiry_date()

	def set_expiry_date(self):
		days, exclude_holidays = get_comp_off_settings()
		if self.docstatus == 0 or self._action == "submit":
			self.custom_expiry_date = (
				get_comp_off_expiry_date(self.employee, self.work_end_date, days, exclude_holidays) if days else None
			)

	def get_days(self):
		return date_diff(self.work_end_date, self.work_from_date) + 1 - (0.5 if self.half_day else 0)

	def on_submit(self):
		if not self.custom_expiry_date:
			return super().on_submit()

		# Same as HRMS, except that these leaves end on their own expiry date, not at the Leave Period
		# end. The balance is read from the leave ledger, whose entries carry their own end date, so
		# earlier requests keep their own expiry when a later one is added to the same allocation.
		days = self.get_days()
		valid_from = add_days(self.work_end_date, 1)
		expiry = getdate(self.custom_expiry_date)

		allocation = self.get_existing_allocation(valid_from)
		if allocation:
			allocation.new_leaves_allocated += days
			allocation.validate()
			allocation.db_set("new_leaves_allocated", allocation.total_leaves_allocated)
			allocation.db_set("total_leaves_allocated", allocation.total_leaves_allocated)
			allocation.to_date = expiry  # only for this ledger entry; the allocation keeps its own end date
			create_additional_leave_ledger_entry(allocation, days, valid_from)
		else:
			allocation = self.create_expiring_allocation(valid_from, expiry, days)

		self.db_set("leave_allocation", allocation.name)

	def create_expiring_allocation(self, valid_from, expiry, days):
		allocation = frappe.get_doc(
			{
				"doctype": "Leave Allocation",
				"employee": self.employee,
				"employee_name": self.employee_name,
				"leave_type": self.leave_type,
				"from_date": valid_from,
				"to_date": expiry,
				"carry_forward": 0,
				"new_leaves_allocated": days,
				"total_leaves_allocated": days,
				"description": self.reason,
			}
		)
		allocation.insert(ignore_permissions=True)
		allocation.submit()
		return allocation

	def on_cancel(self):
		if not (self.custom_expiry_date and self.leave_allocation):
			return super().on_cancel()

		days = self.get_days()
		allocation = frappe.get_doc("Leave Allocation", self.leave_allocation)
		allocation.new_leaves_allocated = max(allocation.new_leaves_allocated - days, 0)
		allocation.validate()
		allocation.db_set("new_leaves_allocated", allocation.total_leaves_allocated)
		allocation.db_set("total_leaves_allocated", allocation.total_leaves_allocated)

		# the reversal has to end on the same day as the entry it reverses
		allocation.to_date = getdate(self.custom_expiry_date)
		create_additional_leave_ledger_entry(allocation, days * -1, add_days(self.work_end_date, 1))
