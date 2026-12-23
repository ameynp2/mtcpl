frappe.ui.form.on("Leave Application", {
	refresh(frm) {
		set_short_leave_dates(frm);
	},

	leave_type(frm) {
		set_short_leave_dates(frm);
	},

	from_date(frm) {
		set_short_leave_dates(frm);
	},

	custom_short_leave_hours(frm) {
		update_short_leave_hours(frm);
	},
});

function is_short_leave(frm) {
	return frm.doc.leave_type === "Short Leave";
}

// a Short Leave is always for a single day
function set_short_leave_dates(frm) {
	if (is_short_leave(frm) && frm.doc.from_date && frm.doc.to_date !== frm.doc.from_date) {
		frm.set_value("to_date", frm.doc.from_date);
	}
}

// the employee enters whole hours; total leave days follows the hours so the balance is in hours
function update_short_leave_hours(frm) {
	if (!is_short_leave(frm)) {
		return;
	}

	const hours = cint(frm.doc.custom_short_leave_hours);
	if (hours > 0) {
		frm.set_value("total_leave_days", hours);
	}
}
