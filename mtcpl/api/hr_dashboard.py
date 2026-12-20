"""HR Dashboard: leave, attendance and check-in details of all employees.

Every list goes through frappe.get_list, so the user's role and user permissions
(company, department ...) still limit what HR sees.
"""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, getdate, nowdate
from hrms.utils.holiday_list import get_holiday_dates_between

HR_ROLES = {"HR Manager", "System Manager"}
SHORT_LEAVE = "Short Leave"
MAX_RANGE_DAYS = 62


def is_hr_user(user=None):
	return bool(HR_ROLES & set(frappe.get_roles(user or frappe.session.user)))


def check_hr_access():
	if not is_hr_user():
		frappe.throw(_("Only HR Manager can view the HR Dashboard."), frappe.PermissionError)


def get_employees(company=None, department=None, branch=None, employee=None):
	filters = {"status": "Active"}
	for key, value in (
		("company", company),
		("department", department),
		("branch", branch),
		("name", employee),
	):
		if value:
			filters[key] = value

	return frappe.get_list(
		"Employee",
		filters=filters,
		fields=[
			"name",
			"employee_name",
			"department",
			"designation",
			"branch",
			"company",
			"default_shift",
			"holiday_list",
		],
		order_by="employee_name asc",
		limit_page_length=0,
	)


def get_holiday_dates(employees, start, end):
	"""Employee -> set of holiday dates (as strings) in the period."""
	cache, result = {}, {}
	for e in employees:
		holiday_list = e.holiday_list or frappe.get_cached_value("Company", e.company, "default_holiday_list")
		if holiday_list not in cache:
			cache[holiday_list] = (
				{str(d) for d in get_holiday_dates_between(holiday_list, start, end)} if holiday_list else set()
			)
		result[e.name] = cache[holiday_list]
	return result


def get_leaves(employees, start, end, statuses=("Open", "Approved")):
	return frappe.get_list(
		"Leave Application",
		filters={
			"employee": ["in", [e.name for e in employees]],
			"docstatus": ["<", 2],
			"status": ["in", list(statuses)],
			"from_date": ["<=", end],
			"to_date": [">=", start],
		},
		fields=[
			"name",
			"employee",
			"leave_type",
			"from_date",
			"to_date",
			"status",
			"half_day",
			"half_day_date",
			"total_leave_days",
			"custom_short_leave_hours",
		],
		limit_page_length=0,
	)


@frappe.whitelist()
def get_filter_defaults():
	check_hr_access()
	return {"today": nowdate()}


@frappe.whitelist()
def get_day_overview(date=None, company=None, department=None, branch=None):
	"""Everyone's state on one date, with the counts for the cards."""
	check_hr_access()
	date = getdate(date or nowdate())
	employees = get_employees(company, department, branch)
	names = [e.name for e in employees]
	if not names:
		return {"date": str(date), "counts": {}, "rows": []}

	attendance = {
		a.employee: a
		for a in frappe.get_list(
			"Attendance",
			filters={"employee": ["in", names], "attendance_date": date, "docstatus": ["<", 2]},
			fields=[
				"name",
				"employee",
				"status",
				"docstatus",
				"working_hours",
				"in_time",
				"out_time",
				"late_entry",
				"early_exit",
				"custom_needs_review",
				"custom_review_reason",
				"custom_short_leave_applied",
				"custom_short_leave_hours",
			],
			limit_page_length=0,
		)
	}

	punches = defaultdict(list)
	for c in frappe.get_list(
		"Employee Checkin",
		filters={"employee": ["in", names], "time": ["between", [date, add_days(date, 1)]]},
		fields=["employee", "time", "log_type"],
		order_by="time asc",
		limit_page_length=0,
	):
		if getdate(c.time) == date:
			punches[c.employee].append(c)

	leaves = defaultdict(list)
	for leave in get_leaves(employees, date, date):
		leaves[leave.employee].append(leave)

	holidays = get_holiday_dates(employees, date, date)
	is_past_or_today = date <= getdate(nowdate())

	rows, counts = [], defaultdict(int)
	for e in employees:
		att = attendance.get(e.name)
		emp_punches = punches.get(e.name, [])
		full_leave = next((x for x in leaves[e.name] if x.leave_type != SHORT_LEAVE), None)
		short_leave = next((x for x in leaves[e.name] if x.leave_type == SHORT_LEAVE), None)

		if att and att.docstatus == 1:
			state = att.status
		elif att:
			state = "Pending review"
		elif full_leave:
			state = "On Leave" if full_leave.status == "Approved" else "Leave (pending approval)"
		elif emp_punches:
			state = "Checked in"
		elif str(date) in holidays[e.name]:
			state = "Holiday"
		else:
			state = "Not marked" if is_past_or_today else ""

		if state == "Work From Home":
			counts["Present"] += 1
		elif state:
			counts[state] += 1
		if short_leave:
			counts["Short Leave"] += 1

		first_in = next((p for p in emp_punches if p.log_type == "IN"), None) or (emp_punches[0] if emp_punches else None)
		last_out = next((p for p in reversed(emp_punches) if p.log_type == "OUT"), None)
		rows.append(
			{
				"employee": e.name,
				"employee_name": e.employee_name,
				"department": e.department,
				"designation": e.designation,
				"state": state,
				"attendance": att.name if att else None,
				"working_hours": att.working_hours if att else None,
				"late_entry": att.late_entry if att else 0,
				"early_exit": att.early_exit if att else 0,
				"review_reason": att.custom_review_reason if att and att.custom_needs_review else None,
				"first_in": first_in.time if first_in else None,
				"last_out": last_out.time if last_out else None,
				"punch_count": len(emp_punches),
				"leave_type": full_leave.leave_type if full_leave else None,
				"short_leave_hours": (
					(att.custom_short_leave_hours if att and att.custom_short_leave_applied else 0)
					or (short_leave.custom_short_leave_hours if short_leave else 0)
				),
			}
		)

	counts["Total"] = len(employees)
	counts["Pending leave approvals"] = frappe.get_list(
		"Leave Application",
		filters={"employee": ["in", names], "docstatus": 0, "status": "Open"},
		fields=["count(name) as n"],
	)[0].n
	return {"date": str(date), "counts": counts, "rows": rows}


@frappe.whitelist()
def get_range_summary(from_date, to_date, company=None, department=None, branch=None):
	"""Per employee: status of each day in the period and the totals."""
	check_hr_access()
	start, end = getdate(from_date), getdate(to_date)
	if end < start:
		frappe.throw(_("To Date cannot be before From Date."))
	if date_diff(end, start) + 1 > MAX_RANGE_DAYS:
		frappe.throw(_("Please choose a period of up to {0} days.").format(MAX_RANGE_DAYS))

	employees = get_employees(company, department, branch)
	names = [e.name for e in employees]
	if not names:
		return {"dates": [], "rows": []}

	attendance = defaultdict(dict)
	for a in frappe.get_list(
		"Attendance",
		filters={"employee": ["in", names], "attendance_date": ["between", [start, end]], "docstatus": ["<", 2]},
		fields=[
			"employee",
			"attendance_date",
			"status",
			"docstatus",
			"working_hours",
			"late_entry",
			"early_exit",
			"custom_short_leave_hours",
		],
		limit_page_length=0,
	):
		attendance[a.employee][str(a.attendance_date)] = a

	leave_days = defaultdict(dict)
	for leave in get_leaves(employees, start, end, statuses=("Approved",)):
		if leave.leave_type == SHORT_LEAVE:
			continue
		day = max(getdate(leave.from_date), start)
		while day <= min(getdate(leave.to_date), end):
			leave_days[leave.employee][str(day)] = leave.leave_type
			day = add_days(day, 1)

	holidays = get_holiday_dates(employees, start, end)
	dates = [str(add_days(start, i)) for i in range(date_diff(end, start) + 1)]

	rows = []
	for e in employees:
		totals = defaultdict(float)
		days = {}
		for d in dates:
			att = attendance[e.name].get(d)
			if att and att.docstatus == 1:
				code = att.status
			elif att:
				code = "Pending review"
			elif d in leave_days[e.name]:
				code = "On Leave"
			elif d in holidays[e.name]:
				code = "Holiday"
			else:
				code = ""
			days[d] = code
			if code == "Work From Home":
				totals["Present"] += 1
			elif code:
				totals[code] += 1
			if att:
				totals["hours"] += att.working_hours or 0
				totals["late"] += cint(att.late_entry)
				totals["early"] += cint(att.early_exit)
				totals["short_leave_hours"] += att.custom_short_leave_hours or 0
		rows.append(
			{
				"employee": e.name,
				"employee_name": e.employee_name,
				"department": e.department,
				"days": days,
				"totals": totals,
			}
		)
	return {"dates": dates, "rows": rows}


@frappe.whitelist()
def get_leave_overview(company=None, department=None, branch=None, from_date=None, to_date=None):
	"""Pending approvals, who is on leave in the period and the leave balance per employee."""
	check_hr_access()
	start, end = getdate(from_date or nowdate()), getdate(to_date or add_days(nowdate(), 14))
	employees = get_employees(company, department, branch)
	by_name = {e.name: e for e in employees}
	if not employees:
		return {"pending": [], "upcoming": [], "balances": [], "leave_types": []}

	def describe(leave):
		e = by_name[leave.employee]
		return {
			**leave,
			"employee_name": e.employee_name,
			"department": e.department,
		}

	pending = [
		describe(leave)
		for leave in frappe.get_list(
			"Leave Application",
			filters={"employee": ["in", list(by_name)], "docstatus": 0, "status": "Open"},
			fields=[
				"name",
				"employee",
				"leave_type",
				"from_date",
				"to_date",
				"status",
				"half_day",
				"total_leave_days",
				"custom_short_leave_hours",
			],
			order_by="from_date asc",
			limit_page_length=0,
		)
	]
	upcoming = [
		describe(leave)
		for leave in sorted(get_leaves(employees, start, end, statuses=("Approved",)), key=lambda x: x.from_date)
	]
	balances, leave_types = get_balances(list(by_name), end if end < getdate(nowdate()) else getdate(nowdate()))
	for row in balances:
		row["employee_name"] = by_name[row["employee"]].employee_name
		row["department"] = by_name[row["employee"]].department
	return {"pending": pending, "upcoming": upcoming, "balances": balances, "leave_types": leave_types}


def get_balances(employees, date):
	"""Allocated / used / remaining per employee and leave type for the allocation period covering date.

	Read from the allocation and the leave ledger, so it stays quick for every employee at once."""
	allocations = frappe.db.sql(
		"""
		select employee, leave_type, from_date, to_date, total_leaves_allocated
		from `tabLeave Allocation`
		where docstatus = 1 and employee in %(employees)s and from_date <= %(date)s and to_date >= %(date)s
		""",
		{"employees": employees, "date": date},
		as_dict=True,
	)
	used = defaultdict(float)
	for u in frappe.db.sql(
		"""
		select employee, leave_type, from_date, -sum(leaves) as leaves
		from `tabLeave Ledger Entry`
		where docstatus = 1 and is_expired = 0 and transaction_type = 'Leave Application'
			and employee in %(employees)s
		group by employee, leave_type, from_date, to_date
		""",
		{"employees": employees},
		as_dict=True,
	):
		used[(u.employee, u.leave_type, getdate(u.from_date))] += u.leaves

	pending = defaultdict(float)
	for p in frappe.db.sql(
		"""
		select employee, leave_type,
			sum(if(leave_type = %(short)s and ifnull(custom_short_leave_hours, 0) > 0, custom_short_leave_hours, total_leave_days)) as days
		from `tabLeave Application`
		where docstatus = 0 and status = 'Open' and employee in %(employees)s
		group by employee, leave_type
		""",
		{"employees": employees, "short": SHORT_LEAVE},
		as_dict=True,
	):
		pending[(p.employee, p.leave_type)] = p.days

	by_employee, leave_types = defaultdict(list), set()
	for a in allocations:
		taken = sum(
			v
			for (emp, lt, from_date), v in used.items()
			if emp == a.employee and lt == a.leave_type and a.from_date <= from_date <= a.to_date
		)
		leave_types.add(a.leave_type)
		by_employee[a.employee].append(
			{
				"leave_type": a.leave_type,
				"total": a.total_leaves_allocated,
				"taken": taken,
				"pending": pending.get((a.employee, a.leave_type), 0),
				"remaining": a.total_leaves_allocated - taken,
			}
		)
	rows = [{"employee": emp, "balances": b} for emp, b in by_employee.items()]
	return rows, sorted(leave_types)


@frappe.whitelist()
def get_checkins(date=None, company=None, department=None, branch=None, employee=None):
	"""Raw check-in punches of a day, flagging employees with a missing IN or OUT."""
	check_hr_access()
	date = getdate(date or nowdate())
	employees = get_employees(company, department, branch, employee)
	by_name = {e.name: e for e in employees}
	if not by_name:
		return {"date": str(date), "rows": []}

	logs = frappe.get_list(
		"Employee Checkin",
		filters={"employee": ["in", list(by_name)], "time": ["between", [date, add_days(date, 1)]]},
		fields=["name", "employee", "time", "log_type", "shift", "device_id", "attendance", "offshift"],
		order_by="employee asc, time asc",
		limit_page_length=0,
	)
	grouped = defaultdict(list)
	for log in logs:
		if getdate(log.time) == date:
			grouped[log.employee].append(log)

	rows = []
	for emp, items in grouped.items():
		kinds = {i.log_type for i in items}
		issue = None
		if "OUT" not in kinds:
			issue = "No OUT punch"
		elif "IN" not in kinds:
			issue = "No IN punch"
		rows.append(
			{
				"employee": emp,
				"employee_name": by_name[emp].employee_name,
				"department": by_name[emp].department,
				"issue": issue,
				"punches": [
					{
						"name": i.name,
						"time": i.time,
						"log_type": i.log_type,
						"shift": i.shift,
						"device_id": i.device_id,
						"attendance": i.attendance,
					}
					for i in items
				],
			}
		)
	# employees without any punch that day are not listed; the Date view shows them as Not marked
	rows.sort(key=lambda r: (r["issue"] is None, r["employee_name"]))
	return {"date": str(date), "rows": rows}
