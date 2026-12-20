frappe.pages["employee-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("My Dashboard"),
		single_column: true,
	});
	const is_hr = !!frappe.boot.mtcpl_is_hr;
	const $root = $(`<div></div>`).appendTo(page.main);
	let $personal = $root;
	let $hr = null;
	if (is_hr) {
		$root.html(`
			<ul class="nav nav-tabs ed-tabs">
				<li class="nav-item"><a class="nav-link" data-tab="personal" href="#">${__("My Dashboard")}</a></li>
				<li class="nav-item"><a class="nav-link" data-tab="hr" href="#">${__("All Employees")}</a></li>
			</ul>
			<div class="ed-tab-personal"></div><div class="ed-tab-hr"></div>`);
		$personal = $root.find(".ed-tab-personal");
		$hr = $root.find(".ed-tab-hr");
	}
	wrapper.employee_dashboard = new EmployeeDashboard(page, $personal);
	if (is_hr) {
		wrapper.hr_dashboard = new HRDashboard($hr);
		wrapper.show_tab = (tab) => {
			$root.find(".ed-tabs .nav-link").removeClass("active").filter(`[data-tab=${tab}]`).addClass("active");
			$personal.toggle(tab === "personal");
			$hr.toggle(tab === "hr");
			wrapper.active_tab = tab;
			(tab === "hr" ? wrapper.hr_dashboard : wrapper.employee_dashboard).load();
		};
		$root.find(".ed-tabs .nav-link").on("click", (e) => {
			e.preventDefault();
			wrapper.show_tab($(e.currentTarget).data("tab"));
		});
		wrapper.active_tab = frappe.boot.mtcpl_has_employee ? "personal" : "hr";
	}
};

frappe.pages["employee-dashboard"].on_page_show = function (wrapper) {
	if (wrapper.show_tab) {
		wrapper.show_tab(wrapper.active_tab);
	} else {
		wrapper.employee_dashboard && wrapper.employee_dashboard.load();
	}
};

const STATUS_CLASS = {
	Present: "ed-present",
	Absent: "ed-absent",
	"Half Day": "ed-half",
	"On Leave": "ed-leave",
	"Work From Home": "ed-present",
};

class EmployeeDashboard {
	constructor(page, $parent) {
		this.page = page;
		const now = new Date();
		this.year = now.getFullYear();
		this.month = now.getMonth() + 1;
		this.data = null;
		this.selected = null;
		this.$body = $(`<div class="ed-root"></div>`).appendTo($parent);
		this.add_style();
		page.set_secondary_action(__("Refresh"), () => this.load(), "refresh");
		page.set_primary_action(__("ERP Workspace"), () => frappe.set_route("Workspaces"), "organization");
		page.add_inner_button(__("Apply Leave"), () => frappe.new_doc("Leave Application"));
		page.add_inner_button(__("My Leaves"), () => frappe.set_route("List", "Leave Application"));
		page.add_inner_button(__("My Attendance"), () => frappe.set_route("List", "Attendance"));
	}

	load() {
		frappe.call({
			method: "mtcpl.api.employee_dashboard.get_dashboard",
			args: { month: this.month, year: this.year },
			callback: (r) => {
				this.data = r.message;
				this.render();
			},
		});
	}

	change_month(delta) {
		this.month += delta;
		if (this.month < 1) {
			this.month = 12;
			this.year -= 1;
		} else if (this.month > 12) {
			this.month = 1;
			this.year += 1;
		}
		this.selected = null;
		this.load();
	}

	render() {
		const d = this.data;
		if (!d || !d.employee) {
			this.$body.html(
				`<div class="ed-card">${__("Your user is not linked to an active Employee record. Please contact HR.")}</div>`
			);
			return;
		}
		this.$body.html(`
			<div class="ed-grid">
				<div class="ed-col">
					${this.profile_html()}
					${this.today_html()}
					${this.leave_balance_html()}
				</div>
				<div class="ed-col ed-wide">
					${this.calendar_html()}
					${this.day_detail_html()}
					${this.recent_leaves_html()}
				</div>
			</div>`);
		this.bind();
	}

	profile_html() {
		const p = this.data.profile;
		const row = (label, value) =>
			value
				? `<div class="ed-row"><span class="ed-muted">${__(label)}</span><span>${frappe.utils.escape_html(String(value))}</span></div>`
				: "";
		const avatar = p.image
			? `<img class="ed-avatar" src="${encodeURI(p.image)}">`
			: `<div class="ed-avatar ed-avatar-ph">${frappe.get_abbr(p.employee_name)}</div>`;
		return `<div class="ed-card">
			<div class="ed-profile">${avatar}
				<div><div class="ed-name">${frappe.utils.escape_html(p.employee_name)}</div>
				<div class="ed-muted">${frappe.utils.escape_html(p.designation || "")}</div></div></div>
			${row("Employee ID", p.name)}
			${row("Department", p.department)}
			${row("Branch", p.branch)}
			${row("Company", p.company)}
			${row("Employment Type", p.employment_type)}
			${row("Date of Joining", p.date_of_joining && frappe.datetime.str_to_user(p.date_of_joining))}
			${row("Reports To", p.reports_to_name)}
			${row("Shift", p.default_shift)}
			${row("Mobile", p.cell_number)}
			${row("Email", p.company_email || p.personal_email)}
		</div>`;
	}

	time_of(value) {
		return value ? frappe.datetime.str_to_user(value).split(" ").slice(1).join(" ") : "—";
	}

	today_html() {
		const d = this.data;
		const day = d.days[d.today] || { punches: [] };
		const punches = day.punches;
		const first_in = punches.find((x) => x.log_type === "IN") || punches[0];
		const last_out = [...punches].reverse().find((x) => x.log_type === "OUT");
		const att = day.attendance;
		const list = punches.length
			? punches
					.map(
						(x) =>
							`<div class="ed-row"><span class="ed-pill ${x.log_type === "OUT" ? "ed-pill-out" : "ed-pill-in"}">${x.log_type || "—"}</span><span>${this.time_of(x.time)}</span></div>`
					)
					.join("")
			: `<div class="ed-muted">${__("No check-ins yet today")}</div>`;
		return `<div class="ed-card"><div class="ed-title">${__("Today")} · ${frappe.datetime.str_to_user(d.today)}</div>
			<div class="ed-inout">
				<div><div class="ed-muted">${__("First In")}</div><div class="ed-big">${this.time_of(first_in && first_in.time)}</div></div>
				<div><div class="ed-muted">${__("Last Out")}</div><div class="ed-big">${this.time_of(last_out && last_out.time)}</div></div>
			</div>
			${att ? `<div class="ed-row"><span class="ed-muted">${__("Attendance")}</span><span>${this.status_label(att)}</span></div>` : ""}
			<div class="ed-sub">${list}</div></div>`;
	}

	status_label(att) {
		if (att.docstatus === 0) return __("Pending HR review");
		return __(att.status);
	}

	leave_balance_html() {
		const rows = this.data.leave_balance;
		const body = rows.length
			? rows
					.map(
						(l) => `<div class="ed-leave-row">
						<div class="ed-leave-head"><b>${frappe.utils.escape_html(l.leave_type)}</b>
						<span class="ed-big-sm">${l.remaining}</span></div>
						<div class="ed-muted">${__("Allocated")} ${l.total} · ${__("Used")} ${l.taken}${l.pending ? ` · ${__("Pending approval")} ${l.pending}` : ""}</div>
						<div class="ed-bar"><span style="width:${l.total ? Math.min(100, (l.taken / l.total) * 100) : 0}%"></span></div>
					</div>`
					)
					.join("")
			: `<div class="ed-muted">${__("No leave allocated")}</div>`;
		return `<div class="ed-card"><div class="ed-title">${__("Leave Balance")}</div>${body}</div>`;
	}

	day_info(date) {
		const d = this.data;
		const att = (d.days[date] || {}).attendance;
		const leave = d.leaves[date];
		if (att) {
			if (att.docstatus === 0) return { cls: "ed-pending", label: __("Pending review") };
			return { cls: STATUS_CLASS[att.status] || "", label: this.status_label(att) };
		}
		if (leave) return { cls: "ed-leave", label: `${leave.leave_type}${leave.status === "Open" ? " (" + __("pending") + ")" : ""}` };
		if (date in d.holidays) return { cls: "ed-holiday", label: d.holidays[date] ? d.holidays[date] : __("Holiday") };
		return { cls: "", label: "" };
	}

	calendar_html() {
		const d = this.data;
		const start = new Date(d.month_start + "T00:00:00");
		const last = new Date(d.month_end + "T00:00:00").getDate();
		const lead = (start.getDay() + 6) % 7; // Monday first
		const counts = { Present: 0, Absent: 0, "Half Day": 0, Leave: 0, Holiday: 0 };
		let cells = "";
		for (let i = 0; i < lead; i++) cells += `<div class="ed-day ed-empty"></div>`;
		for (let n = 1; n <= last; n++) {
			const date = `${d.month_start.slice(0, 8)}${String(n).padStart(2, "0")}`;
			const info = this.day_info(date);
			const att = (d.days[date] || {}).attendance;
			if (att && att.docstatus === 1) {
				if (att.status === "Present" || att.status === "Work From Home") counts.Present++;
				else if (att.status === "Absent") counts.Absent++;
				else if (att.status === "Half Day") counts["Half Day"]++;
				else if (att.status === "On Leave") counts.Leave++;
			} else if (!att && info.cls === "ed-leave") counts.Leave++;
			else if (!att && info.cls === "ed-holiday") counts.Holiday++;
			const punches = (d.days[date] || { punches: [] }).punches;
			const times = punches.length
				? `${this.time_of(punches[0].time)}${punches.length > 1 ? " – " + this.time_of(punches[punches.length - 1].time) : ""}`
				: "";
			cells += `<div class="ed-day ${info.cls} ${date === d.today ? "ed-today" : ""} ${date === this.selected ? "ed-selected" : ""}" data-date="${date}" title="${frappe.utils.escape_html(info.label)}">
				<div class="ed-daynum">${n}</div><div class="ed-daylabel">${frappe.utils.escape_html(info.label)}</div><div class="ed-daytime">${times}</div></div>`;
		}
		const names = [__("Mon"), __("Tue"), __("Wed"), __("Thu"), __("Fri"), __("Sat"), __("Sun")];
		const month_name = frappe.datetime.str_to_user(d.month_start);
		const title = new Date(d.month_start + "T00:00:00").toLocaleString(frappe.boot.lang || "en", { month: "long", year: "numeric" });
		const legend = [
			["ed-present", __("Present"), counts.Present],
			["ed-absent", __("Absent"), counts.Absent],
			["ed-half", __("Half Day"), counts["Half Day"]],
			["ed-leave", __("Leave"), counts.Leave],
			["ed-holiday", __("Holiday"), counts.Holiday],
			["ed-pending", __("Pending review"), ""],
		]
			.map(([cls, label, n]) => `<span class="ed-legend"><i class="${cls}"></i>${label}${n !== "" ? ` <b>${n}</b>` : ""}</span>`)
			.join("");
		return `<div class="ed-card">
			<div class="ed-cal-head"><button class="btn btn-xs btn-default ed-prev">‹</button>
			<div class="ed-title" title="${month_name}">${title}</div>
			<button class="btn btn-xs btn-default ed-next">›</button></div>
			<div class="ed-legends">${legend}</div>
			<div class="ed-cal">${names.map((n) => `<div class="ed-dow">${n}</div>`).join("")}${cells}</div></div>`;
	}

	day_detail_html() {
		const date = this.selected;
		if (!date) return "";
		const day = this.data.days[date] || { punches: [] };
		const att = day.attendance;
		const info = this.day_info(date);
		const punches = day.punches.length
			? day.punches
					.map((x) => `<span class="ed-pill ${x.log_type === "OUT" ? "ed-pill-out" : "ed-pill-in"}">${x.log_type || "—"}</span> ${this.time_of(x.time)}`)
					.join(" &nbsp; ")
			: __("No check-ins");
		const extra = att
			? `<div class="ed-row"><span class="ed-muted">${__("Working Hours")}</span><span>${att.working_hours ? att.working_hours.toFixed(2) : "—"}</span></div>
				${att.late_entry ? `<div class="ed-row"><span class="ed-muted">${__("Late Entry")}</span><span>${__("Yes")}</span></div>` : ""}
				${att.early_exit ? `<div class="ed-row"><span class="ed-muted">${__("Early Exit")}</span><span>${__("Yes")}</span></div>` : ""}
				${att.custom_needs_review ? `<div class="ed-row"><span class="ed-muted">${__("Review Reason")}</span><span>${frappe.utils.escape_html(att.custom_review_reason || "")}</span></div>` : ""}`
			: "";
		return `<div class="ed-card"><div class="ed-title">${frappe.datetime.str_to_user(date)} ${info.label ? "· " + frappe.utils.escape_html(info.label) : ""}</div>
			<div>${punches}</div>${extra}</div>`;
	}

	recent_leaves_html() {
		const rows = this.data.recent_leaves;
		if (!rows.length) return "";
		return `<div class="ed-card"><div class="ed-title">${__("Recent Leave Applications")}</div>${rows
			.map(
				(l) => `<div class="ed-row"><a href="/app/leave-application/${encodeURIComponent(l.name)}">${frappe.utils.escape_html(l.leave_type)}</a>
				<span>${frappe.datetime.str_to_user(l.from_date)}${l.from_date !== l.to_date ? " → " + frappe.datetime.str_to_user(l.to_date) : ""} · ${l.total_leave_days}d</span>
				<span class="ed-muted">${__(l.status)}</span></div>`
			)
			.join("")}</div>`;
	}

	bind() {
		this.$body.find(".ed-prev").on("click", () => this.change_month(-1));
		this.$body.find(".ed-next").on("click", () => this.change_month(1));
		this.$body.find(".ed-day[data-date]").on("click", (e) => {
			this.selected = $(e.currentTarget).data("date");
			this.render();
		});
	}

	add_style() {
		if ($("#ed-style").length) return;
		$(`<style id="ed-style">
			.ed-grid{display:grid;grid-template-columns:minmax(260px,340px) 1fr;gap:16px;align-items:start}
			@media(max-width:900px){.ed-grid{grid-template-columns:1fr}}
			.ed-col{display:flex;flex-direction:column;gap:16px;min-width:0}
			.ed-card{background:var(--card-bg);border:1px solid var(--border-color);border-radius:var(--border-radius-md);padding:16px}
			.ed-title{font-weight:600;margin-bottom:10px}
			.ed-muted{color:var(--text-muted);font-size:var(--text-sm)}
			.ed-row{display:flex;justify-content:space-between;gap:12px;padding:5px 0;font-size:var(--text-sm)}
			.ed-profile{display:flex;gap:12px;align-items:center;margin-bottom:8px}
			.ed-avatar{width:52px;height:52px;border-radius:50%;object-fit:cover}
			.ed-avatar-ph{display:flex;align-items:center;justify-content:center;background:var(--bg-light-gray);font-weight:600}
			.ed-name{font-size:var(--text-lg);font-weight:600}
			.ed-inout{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:8px}
			.ed-big{font-size:20px;font-weight:600}.ed-big-sm{font-size:18px;font-weight:600}
			.ed-sub{margin-top:8px;border-top:1px solid var(--border-color);padding-top:6px}
			.ed-pill{display:inline-block;min-width:34px;text-align:center;border-radius:10px;padding:0 8px;font-size:11px;font-weight:600}
			.ed-pill-in{background:var(--green-100,#e4f5e9);color:var(--green-700,#2b6b3f)}
			.ed-pill-out{background:var(--orange-100,#fdf0dc);color:var(--orange-700,#8a5a14)}
			.ed-leave-row{padding:8px 0;border-top:1px solid var(--border-color)}
			.ed-leave-row:first-of-type{border-top:0}
			.ed-leave-head{display:flex;justify-content:space-between;align-items:baseline}
			.ed-bar{height:5px;background:var(--bg-light-gray);border-radius:3px;margin-top:6px;overflow:hidden}
			.ed-bar span{display:block;height:100%;background:var(--primary)}
			.ed-cal-head{display:flex;justify-content:space-between;align-items:center}
			.ed-cal-head .ed-title{margin:0}
			.ed-legends{display:flex;flex-wrap:wrap;gap:12px;margin:10px 0;font-size:var(--text-sm)}
			.ed-legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}
			.ed-cal{display:grid;grid-template-columns:repeat(7,1fr);gap:4px}
			.ed-dow{text-align:center;color:var(--text-muted);font-size:var(--text-sm);padding:4px 0}
			.ed-day{min-height:68px;border:1px solid var(--border-color);border-radius:var(--border-radius);padding:4px 6px;cursor:pointer;overflow:hidden;font-size:11px}
			.ed-day.ed-empty{border:0;cursor:default}
			.ed-daynum{font-weight:600;font-size:13px}
			.ed-daylabel{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
			.ed-daytime{color:var(--text-muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
			.ed-day.ed-today{outline:2px solid var(--primary)}
			.ed-day.ed-selected{box-shadow:0 0 0 2px var(--primary) inset}
			.ed-present{background:var(--green-100,#e4f5e9)}.ed-absent{background:var(--red-100,#fde8e8)}
			.ed-half{background:var(--yellow-100,#fdf6d8)}.ed-leave{background:var(--blue-100,#e3f0fd)}
			.ed-holiday{background:var(--orange-100,#ffefd9);border-left:3px solid var(--orange-500,#f59e0b)}
			.ed-holiday .ed-daylabel{color:var(--orange-700,#b45309);font-weight:500}
			.ed-pending{background:var(--bg-purple,#efe8fa);border-style:dashed}
			i.ed-present,i.ed-absent,i.ed-half,i.ed-leave,i.ed-holiday,i.ed-pending{border:1px solid var(--border-color)}
		</style>`).appendTo("head");
	}
}


const HR_CELL = {
	Present: ["P", "ed-present"],
	"Work From Home": ["W", "ed-present"],
	Absent: ["A", "ed-absent"],
	"Half Day": ["H", "ed-half"],
	"On Leave": ["L", "ed-leave"],
	Holiday: ["•", "ed-holiday"],
	"Pending review": ["R", "ed-pending"],
};

const HR_STATE_CLASS = {
	Present: "ed-present",
	"Work From Home": "ed-present",
	"Checked in": "ed-present",
	Absent: "ed-absent",
	"Not marked": "ed-absent",
	"Half Day": "ed-half",
	"On Leave": "ed-leave",
	"Leave (pending approval)": "ed-leave",
	Holiday: "ed-holiday",
	"Pending review": "ed-pending",
};

class HRDashboard {
	constructor($parent) {
		const today = frappe.datetime.get_today();
		this.view = "day";
		this.f = { date: today, from: frappe.datetime.month_start(), to: today, employee: null, company: null, department: null, branch: null };
		this.$root = $(`<div class="hd-root">
			<div class="hd-filters"></div>
			<ul class="nav nav-pills hd-views">
				${[
					["day", __("Day Overview")],
					["range", __("Attendance Period")],
					["leave", __("Leaves")],
					["checkin", __("Check-ins")],
				]
					.map(([v, l]) => `<li class="nav-item"><a class="nav-link" href="#" data-view="${v}">${l}</a></li>`)
					.join("")}
			</ul>
			<div class="hd-body"></div></div>`).appendTo($parent);
		this.$body = this.$root.find(".hd-body");
		this.add_style();
		this.make_filters();
		this.$root.find(".hd-views .nav-link").on("click", (e) => {
			e.preventDefault();
			this.view = $(e.currentTarget).data("view");
			this.load();
		});
	}

	make_filters() {
		const $f = this.$root.find(".hd-filters");
		this.controls = {};
		const add = (name, df) => {
			const $wrap = $(`<div class="hd-filter"></div>`).appendTo($f);
			this.controls[name] = frappe.ui.form.make_control({
				parent: $wrap,
				df: { ...df, fieldname: name, change: () => this.on_filter_change(name) },
				render_input: true,
			});
			if (df.default) this.controls[name].set_value(df.default);
		};
		add("date", { fieldtype: "Date", label: __("Date"), default: this.f.date });
		add("from", { fieldtype: "Date", label: __("From Date"), default: this.f.from });
		add("to", { fieldtype: "Date", label: __("To Date"), default: this.f.to });
		add("company", { fieldtype: "Link", options: "Company", label: __("Company") });
		add("department", { fieldtype: "Link", options: "Department", label: __("Department") });
		add("branch", { fieldtype: "Link", options: "Branch", label: __("Branch") });
		add("employee", { fieldtype: "Link", options: "Employee", label: __("Employee") });
	}

	on_filter_change(name) {
		if (!this.ready) return;
		const value = this.controls[name].get_value() || null;
		if (this.f[name] === value) return;
		this.f[name] = value;
		this.load();
	}

	filters() {
		const { company, department, branch } = this.f;
		return { company, department, branch };
	}

	load() {
		this.ready = true;
		const v = this.view;
		this.$root.find(".hd-views .nav-link").removeClass("active").filter(`[data-view=${v}]`).addClass("active");
		const show = { day: ["date"], range: ["from", "to"], leave: ["from", "to"], checkin: ["date", "employee"] }[v];
		for (const name of ["date", "from", "to", "employee"]) {
			$(this.controls[name].wrapper).closest(".hd-filter").toggle(show.includes(name));
		}
		this.$body.html(`<div class="ed-muted">${__("Loading...")}</div>`);
		const method = {
			day: "get_day_overview",
			range: "get_range_summary",
			leave: "get_leave_overview",
			checkin: "get_checkins",
		}[v];
		const args = { ...this.filters() };
		if (v === "day" || v === "checkin") args.date = this.f.date;
		if (v === "range" || v === "leave") {
			args.from_date = this.f.from;
			args.to_date = this.f.to;
		}
		if (v === "checkin") args.employee = this.f.employee;
		frappe.call({
			method: `mtcpl.api.hr_dashboard.${method}`,
			args,
			callback: (r) => {
				if (v !== this.view) return;
				this.$body.html(this[`${v}_html`](r.message));
				this.bind_body();
			},
		});
	}

	esc(value) {
		return frappe.utils.escape_html(value == null ? "" : String(value));
	}

	time_of(value) {
		return value ? frappe.datetime.str_to_user(value).split(" ").slice(1).join(" ") : "—";
	}

	emp_link(row) {
		return `<a href="/app/employee/${encodeURIComponent(row.employee)}">${this.esc(row.employee_name)}</a>
			<div class="ed-muted">${this.esc(row.department || "")}</div>`;
	}

	// Tables are built once per load; search, status filter and paging redraw only the table.
	table(id, head, rows, empty, opts = {}) {
		const old = this.tables && this.tables[id];
		this.tables = this.tables || {};
		this.tables[id] = {
			head,
			rows,
			empty,
			opts,
			page: 1,
			q: old ? old.q : "",
			state: old ? old.state : "",
			size: old ? old.size : 25,
		};
		return `<div class="hd-table-wrap" data-table="${id}">${this.table_html(id)}</div>`;
	}

	table_html(id) {
		const t = this.tables[id];
		const q = t.q.trim().toLowerCase();
		const rows = t.rows.filter((r) => (!q || r.text.includes(q)) && (!t.state || r.state === t.state));
		const pages = Math.max(1, Math.ceil(rows.length / t.size));
		t.page = Math.min(t.page, pages);
		const shown = rows.slice((t.page - 1) * t.size, t.page * t.size);

		const states = t.opts.states
			? `<select class="form-control input-xs hd-state"><option value="">${__("All statuses")}</option>${t.opts.states
					.map((x) => `<option value="${this.esc(x)}" ${x === t.state ? "selected" : ""}>${this.esc(__(x))}</option>`)
					.join("")}</select>`
			: "";
		const toolbar = `<div class="hd-toolbar">
			<input type="search" class="form-control input-xs hd-q" placeholder="${__("Search employee")}" value="${this.esc(t.q)}">
			${states}<span class="ed-muted hd-count">${rows.length} ${__("of")} ${t.rows.length}</span></div>`;

		const from = rows.length ? (t.page - 1) * t.size + 1 : 0;
		const pager = `<div class="hd-pager"><span class="ed-muted">${from}–${from ? from + shown.length - 1 : 0} ${__("of")} ${rows.length}</span>
			<select class="form-control input-xs hd-size">${[10, 25, 50, 100]
				.map((n) => `<option ${n === t.size ? "selected" : ""}>${n}</option>`)
				.join("")}</select>
			<button class="btn btn-xs btn-default hd-prev" ${t.page <= 1 ? "disabled" : ""}>‹</button>
			<span>${t.page} / ${pages}</span>
			<button class="btn btn-xs btn-default hd-next" ${t.page >= pages ? "disabled" : ""}>›</button></div>`;

		const body = shown.length
			? `<table class="table table-sm hd-table ${t.opts.cls || ""}"><thead><tr>${t.head.join("")}</tr></thead><tbody>${shown
					.map((r) => r.html)
					.join("")}</tbody></table>`
			: `<div class="ed-muted hd-empty">${rows.length || t.rows.length ? __("No matching employees") : t.empty}</div>`;
		return `<div class="ed-card">${t.opts.note || ""}${toolbar}<div class="hd-scroll">${body}</div>${pager}</div>`;
	}

	redraw(id) {
		const $wrap = this.$body.find(`.hd-table-wrap[data-table="${id}"]`);
		const had_focus = $wrap.find(".hd-q").is(":focus");
		$wrap.html(this.table_html(id));
		if (had_focus) {
			const $q = $wrap.find(".hd-q").focus();
			$q[0].setSelectionRange(this.tables[id].q.length, this.tables[id].q.length);
		}
	}

	row(emp, html, state) {
		return { html, state: state || "", text: `${emp.employee_name} ${emp.employee} ${emp.department || ""}`.toLowerCase() };
	}

	th(label) {
		return `<th>${label}</th>`;
	}

	day_html(d) {
		const c = d.counts || {};
		const card = (label, key, cls) =>
			`<div class="hd-stat ${cls || ""} ${this.tables && this.tables.day && this.tables.day.state === key ? "hd-active" : ""}" data-state="${key}"><div class="hd-num">${c[key] || 0}</div><div class="ed-muted">${label}</div></div>`;
		const cards = `<div class="hd-stats">
			${card(__("Employees"), "Total")}${card(__("Present"), "Present", "ed-present")}${card(__("Absent"), "Absent", "ed-absent")}
			${card(__("Half Day"), "Half Day", "ed-half")}${card(__("On Leave"), "On Leave", "ed-leave")}
			${card(__("Short Leave"), "Short Leave", "ed-leave")}${card(__("Checked in, no attendance"), "Checked in", "ed-present")}
			${card(__("Pending review"), "Pending review", "ed-pending")}${card(__("Not marked"), "Not marked", "ed-absent")}
			${card(__("Leave approvals pending"), "Pending leave approvals")}</div>`;
		const rows = d.rows.map((r) =>
			this.row(
				r,
				`<tr><td>${this.emp_link(r)}</td>
			<td><span class="hd-chip ${HR_STATE_CLASS[r.state] || ""}">${this.esc(r.state ? __(r.state) : "")}</span>
				${r.leave_type ? `<div class="ed-muted">${this.esc(r.leave_type)}</div>` : ""}
				${r.short_leave_hours ? `<div class="ed-muted">${__("Short Leave")} ${r.short_leave_hours}h</div>` : ""}
				${r.review_reason ? `<div class="ed-muted">${this.esc(r.review_reason)}</div>` : ""}</td>
			<td>${this.time_of(r.first_in)}</td><td>${this.time_of(r.last_out)}</td>
			<td>${r.working_hours ? r.working_hours.toFixed(2) : "—"}</td>
			<td>${r.late_entry ? __("Late") : ""} ${r.early_exit ? __("Early exit") : ""}</td>
			<td>${r.punch_count ? `<a href="#" class="hd-punches" data-employee="${this.esc(r.employee)}">${r.punch_count}</a>` : "0"}</td></tr>`,
				r.state
			)
		);
		const states = [...new Set(d.rows.map((r) => r.state).filter(Boolean))];
		return (
			cards +
			this.table(
				"day",
				[__("Employee"), __("Status"), __("First In"), __("Last Out"), __("Hours"), __("Flags"), __("Punches")].map(this.th),
				rows,
				__("No employees found"),
				{ states }
			)
		);
	}

	range_html(d) {
		const head = [`<th class="hd-sticky">${__("Employee")}</th>`]
			.concat(d.dates.map((x) => `<th class="hd-dcell">${x.slice(8)}</th>`))
			.concat(["P", "A", "H", "L", __("Late"), __("Hours"), __("SL h")].map((x) => `<th class="hd-dcell hd-total">${x}</th>`));
		const rows = d.rows.map((r) => {
			const cells = d.dates
				.map((x) => {
					const [letter, cls] = HR_CELL[r.days[x]] || ["", ""];
					return `<td class="hd-dcell ${cls}" title="${this.esc(x + " " + (r.days[x] || ""))}">${letter}</td>`;
				})
				.join("");
			const t = r.totals;
			const totals = [t.Present, t.Absent, t["Half Day"], t["On Leave"], t.late, t.hours && t.hours.toFixed(1), t.short_leave_hours]
				.map((v) => `<td class="hd-dcell hd-total">${v || ""}</td>`)
				.join("");
			return this.row(r, `<tr><td class="hd-sticky">${this.emp_link(r)}</td>${cells}${totals}</tr>`);
		});
		return this.table("range", head, rows, __("No employees found"), {
			cls: "hd-grid",
			note: `<div class="ed-muted hd-note">${__("P Present · A Absent · H Half Day · L Leave · • Holiday · R Pending review · SL h = Short Leave hours")}</div>`,
		});
	}

	leave_html(d) {
		const period = (l) =>
			`${frappe.datetime.str_to_user(l.from_date)}${l.from_date !== l.to_date ? " → " + frappe.datetime.str_to_user(l.to_date) : ""}`;
		const amount = (l) =>
			l.leave_type === "Short Leave" && l.custom_short_leave_hours ? `${l.custom_short_leave_hours} ${__("h")}` : `${l.total_leave_days} ${__("d")}`;
		const link = (l) => `<a href="/app/leave-application/${encodeURIComponent(l.name)}">${this.esc(l.leave_type)}</a>`;
		const row = (l) =>
			this.row(
				l,
				`<tr><td>${this.emp_link(l)}</td><td>${link(l)}</td><td>${period(l)}</td><td>${amount(l)}</td><td>${this.esc(__(l.status))}</td></tr>`
			);
		const head = [__("Employee"), __("Leave Type"), __("Period"), __("Amount"), __("Status")].map(this.th);
		const types = d.leave_types;
		const balance_rows = d.balances
			.sort((a, b) => a.employee_name.localeCompare(b.employee_name))
			.map((r) => {
				const cells = types
					.map((t) => {
						const b = r.balances.find((x) => x.leave_type === t);
						return `<td>${b ? `<b>${b.remaining}</b> <span class="ed-muted">/ ${b.total}${b.pending ? ` · ${b.pending} ${__("pending")}` : ""}</span>` : "—"}</td>`;
					})
					.join("");
				return this.row(r, `<tr><td>${this.emp_link(r)}</td>${cells}</tr>`);
			});
		return `<div class="hd-section">${__("Pending Approval")} (${d.pending.length})</div>${this.table("pending", head, d.pending.map(row), __("Nothing pending"))}
			<div class="hd-section">${__("Approved Leave in Period")} (${d.upcoming.length})</div>${this.table("upcoming", head, d.upcoming.map(row), __("No approved leave in this period"))}
			<div class="hd-section">${__("Leave Balance")} <span class="ed-muted">${__("remaining / allocated, current allocation period")}</span></div>
			${this.table("balance", [__("Employee"), ...types].map(this.th), balance_rows, __("No leave allocated"))}`;
	}

	checkin_html(d) {
		const rows = d.rows.map((r) => {
			const with_attendance = r.punches.find((p) => p.attendance);
			return this.row(
				r,
				`<tr><td>${this.emp_link(r)}${r.issue ? `<div class="hd-issue">${this.esc(__(r.issue))}</div>` : ""}</td>
			<td>${r.punches
				.map(
					(p) =>
						`<span class="ed-pill ${p.log_type === "OUT" ? "ed-pill-out" : "ed-pill-in"}">${this.esc(p.log_type || "—")}</span> ${this.time_of(p.time)}${p.device_id ? ` <span class="ed-muted">${this.esc(p.device_id)}</span>` : ""}`
				)
				.join("<br>")}</td>
			<td>${r.punches[0].shift ? this.esc(r.punches[0].shift) : ""}</td>
			<td>${with_attendance ? `<a href="/app/attendance/${encodeURIComponent(with_attendance.attendance)}">${this.esc(with_attendance.attendance)}</a>` : "—"}</td></tr>`,
				r.issue ? "Missing punch" : "Complete"
			);
		});
		return this.table(
			"checkin",
			[__("Employee"), __("Punches"), __("Shift"), __("Attendance")].map(this.th),
			rows,
			__("No check-ins on this date"),
			{ states: ["Missing punch", "Complete"] }
		);
	}

	bind_body() {
		const id = (el) => $(el).closest(".hd-table-wrap").data("table");
		const table = (el) => this.tables[id(el)];
		let timer;
		this.$body
			.off(".hd")
			.on("input.hd", ".hd-q", (e) => {
				clearTimeout(timer);
				timer = setTimeout(() => {
					const t = table(e.currentTarget);
					t.q = e.currentTarget.value;
					t.page = 1;
					this.redraw(id(e.currentTarget));
				}, 200);
			})
			.on("change.hd", ".hd-state", (e) => {
				const t = table(e.currentTarget);
				t.state = e.currentTarget.value;
				t.page = 1;
				this.redraw(id(e.currentTarget));
			})
			.on("change.hd", ".hd-size", (e) => {
				const t = table(e.currentTarget);
				t.size = cint(e.currentTarget.value);
				t.page = 1;
				this.redraw(id(e.currentTarget));
			})
			.on("click.hd", ".hd-prev, .hd-next", (e) => {
				const t = table(e.currentTarget);
				t.page += $(e.currentTarget).hasClass("hd-next") ? 1 : -1;
				this.redraw(id(e.currentTarget));
			})
			.on("click.hd", ".hd-stat[data-state]", (e) => {
				const state = $(e.currentTarget).data("state");
				const t = this.tables.day;
				if (!t || !(t.opts.states || []).includes(state)) return;
				t.state = t.state === state ? "" : state;
				t.page = 1;
				this.$body.find(".hd-stat").removeClass("hd-active");
				if (t.state) $(e.currentTarget).addClass("hd-active");
				this.redraw("day");
			})
			.on("click.hd", ".hd-punches", (e) => {
				e.preventDefault();
				const employee = $(e.currentTarget).data("employee");
				this.view = "checkin";
				this.f.employee = employee;
				this.controls.employee.set_value(employee);
				this.load();
			});
	}

	add_style() {
		if ($("#hd-style").length) return;
		$(`<style id="hd-style">
			.ed-tabs{margin-bottom:16px}
			.hd-filters{display:flex;flex-wrap:wrap;gap:12px;margin-bottom:8px}
			.hd-filter{min-width:150px}
			.hd-views{margin:4px 0 14px}
			.hd-stats{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:10px;margin-bottom:14px}
			.hd-stat{border:1px solid var(--border-color);border-radius:var(--border-radius-md);padding:10px 12px;cursor:pointer}
			.hd-stat.hd-active{box-shadow:0 0 0 2px var(--primary) inset}
			.hd-num{font-size:24px;font-weight:600}
			.hd-section{font-weight:600;margin:18px 0 8px}
			.hd-scroll{overflow-x:auto}
			.hd-toolbar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:8px 0}
			.hd-toolbar .hd-q{max-width:240px}.hd-toolbar .hd-state{max-width:200px}
			.hd-count{margin-left:auto}
			.hd-pager{display:flex;gap:10px;align-items:center;justify-content:flex-end;margin-top:10px}
			.hd-pager .hd-size{width:70px}
			.hd-empty{padding:12px 0}
			.hd-table{margin:0;font-size:var(--text-sm)}
			.hd-table td,.hd-table th{vertical-align:top;white-space:nowrap}
			.hd-chip{display:inline-block;border-radius:10px;padding:1px 8px;font-size:11px;font-weight:600}
			.hd-issue{color:var(--red-600,#c0392b);font-size:var(--text-sm)}
			.hd-grid .hd-dcell{text-align:center;min-width:26px;padding:4px 2px;font-size:11px}
			.hd-grid .hd-total{background:var(--bg-light-gray);font-weight:600}
			.hd-sticky{position:sticky;left:0;background:var(--card-bg);z-index:1;min-width:170px}
		</style>`).appendTo("head");
	}
}
