import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


class MTCPLSettings(Document):
	def validate(self):
		days = cint(self.comp_off_expiry_days)
		if days < 0 or days == 1:
			# the leave allocation created for a Compensatory Off must span at least two days
			frappe.throw(_("Compensatory Off Expiry must be 0 (not used) or at least 2 days."))
		if not days:
			self.comp_off_exclude_holidays = 0
