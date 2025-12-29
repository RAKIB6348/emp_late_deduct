# models/res_config_settings.py

from odoo import models, fields, api
from datetime import datetime, timedelta,date
import pytz
from dateutil.relativedelta import relativedelta


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    late_checkin_limit = fields.Integer(string="Late Check-in Limit", config_parameter='late_checkin.limit')
    salary_deduction_days = fields.Float(string="Salary Deduction (Days)", config_parameter='late_checkin.deduction_days')
    tolerance_time_for_late_check_in = fields.Integer(
            string="Tolerance Time For Late Check-In (Minutes)",
            config_parameter='late_checkin.tolerance_time'
        )


class HrAttendance(models.Model):
    _inherit = 'hr.attendance'

    late_checkin_ref_id = fields.Many2one('late.check.in', string='Late Check-in Reference')
    late_check_in = fields.Boolean(string="Late Check-in")


class LateCheckIn(models.Model):
    _name = 'late.check.in'
    _description = 'Late Check In Record'
    _rec_name = 'employee_id'

    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)
    total_late_checkins = fields.Integer(string='Total Late Check-ins', compute="_compute_total_late_checkins", store=True)
    deducted_days = fields.Float(string='Deducted Salary (Days)', compute="_compute_deducted_days", store=True)
    attendance_ids = fields.One2many('hr.attendance', 'late_checkin_ref_id', string='Late Attendance Records')
    deducted_amount = fields.Float(string='Deducted Salary Amount', compute="_compute_deducted_amount", store=True)
    date_from = fields.Date(string='Date From', required=True,
                            help="Start date for Deduction",
                            default=lambda self: fields.Date.to_string(
                                date.today().replace(day=1)))
    date_to = fields.Date(string='Date To', required=True,
                          help="End date for Deduction",
                          default=lambda self: fields.Date.to_string(
                              (datetime.now() + relativedelta(months=+1, day=1,
                                                              days=-1)).date()))
    
    state = fields.Selection([
        ('draft', 'Draft'),
        ('approve', 'Approved'),
        ('cancel', 'Cancelled'),
    ], string='State', default='draft')

    def action_approve(self):
        """Approve and ensure deduction values are updated."""
        for rec in self:
            rec._compute_total_late_checkins()
            rec._compute_deducted_days()
            rec._compute_deducted_amount()
            rec.state = 'approve'

    def action_cancel(self):
        """Cancel the late check-in record."""
        for rec in self:
            rec.state = 'cancel'
    
    @api.depends('attendance_ids')
    def _compute_total_late_checkins(self):
        for rec in self:
            rec.total_late_checkins = len(rec.attendance_ids)


    @api.depends('total_late_checkins')
    def _compute_deducted_days(self):
        limit = int(self.env['ir.config_parameter'].sudo().get_param('late_checkin.limit', 3))
        deduction = float(self.env['ir.config_parameter'].sudo().get_param('late_checkin.deduction_days', 1.0))
        for rec in self:
            rec.deducted_days = (rec.total_late_checkins // limit) * deduction if limit else 0

    @api.model
    def get_working_days_this_month(self, employee, date_from, date_to):
        """
        Calculate the total working days in the specific date range (date_from to date_to)
        for the given employee based on their resource calendar.
        """
        # Get the employee's calendar
        calendar = employee.resource_calendar_id
        if not calendar:
            return 0  # Return 0 if the employee doesn't have a resource calendar

        # Directly use date_from and date_to as they are already date objects
        start_date = date_from
        end_date = date_to

        # Calculate the working days for the given date range
        working_days = 0
        for day in range((end_date - start_date).days + 1):
            current_day = start_date + timedelta(days=day)
            day_of_week = current_day.weekday()  # Monday = 0

            # Check if the current day is a working day
            working_day_lines = calendar.attendance_ids.filtered(lambda l: int(l.dayofweek) == day_of_week)
            if working_day_lines:
                working_days += 1

        print(f"########################Total working days for {employee.name} from {date_from} to {date_to}: {working_days}")
        return working_days


    @api.depends('employee_id', 'deducted_days', 'date_from', 'date_to')
    def _compute_deducted_amount(self):
        """
        Compute the deducted amount based on the employee's wage, total working days,
        and deducted days within the date range (date_from and date_to).
        """
        for rec in self:
            # Fetch employee contract details (wage, working days)
            contract = self.env['hr.contract'].search([
                ('employee_id', '=', rec.employee_id.id),
                ('state', '=', 'open')
            ], limit=1)

            if contract and contract.wage:
                # Pass the date_from and date_to from the model to the method
                total_working_days = self.get_working_days_this_month(
                    rec.employee_id, rec.date_from, rec.date_to)

                # Calculate per day salary based on total working days
                per_day_salary = contract.wage / total_working_days if total_working_days else 0.0

                # Calculate the deducted amount
                rec.deducted_amount = rec.deducted_days * per_day_salary
            else:
                rec.deducted_amount = 0.0


    @api.model
    def update_late_checkin_records(self):
        employees = self.env['hr.employee'].search([])
        today = date.today()
        start_date = today.replace(day=1)  # First day of the current month
        end_date = (today.replace(day=1) + relativedelta(day=31))

        # ✅ tolerance time (minutes) settings থেকে আনা
        tolerance_min = int(self.env['ir.config_parameter'].sudo().get_param(
            'late_checkin.tolerance_time', 0
        ) or 0)

        for emp in employees:
            # Get employee calendar and timezone
            calendar = emp.resource_calendar_id
            tz = emp.tz or 'UTC'

            # Fetch attendances within the date range
            attendances = self.env['hr.attendance'].search([
                    ('employee_id', '=', emp.id),
                    ('check_in', '!=', False),
                    ('check_in', '>=', start_date),
                    ('check_in', '<=', end_date)
                ])

            late_attendances = []

            for att in attendances:
                # Get local datetime
                check_in_local = att.check_in.astimezone(pytz.timezone(tz))
                check_in_time = check_in_local.time()
                check_in_day = check_in_local.weekday()  # Monday = 0

                # Find matching attendance line from resource.calendar
                day_lines = calendar.attendance_ids.filtered(lambda l: int(l.dayofweek) == check_in_day)
                for line in day_lines:
                    scheduled_time = timedelta(hours=line.hour_from)

                    # ✅ scheduled_time এর সাথে tolerance যোগ করা (allowed start time)
                    allowed_time = scheduled_time + timedelta(minutes=tolerance_min)

                    actual_time = timedelta(hours=check_in_time.hour, minutes=check_in_time.minute)

                    # ✅ Late if actual_time > (scheduled_time + tolerance)
                    if actual_time > allowed_time:
                        late_attendances.append(att.id)
                        break  # Don't check other shifts if already late

            # Save into your custom model
            if late_attendances:
                record = self.search([('employee_id', '=', emp.id)], limit=1)
                if not record:
                    record = self.create({'employee_id': emp.id})
                record.write({
                    'attendance_ids': [(6, 0, late_attendances)]
                })


    @api.model
    def cron_update_late_checkin_records(self):
        """
        This method will be triggered by the cron job to update late check-in records
        for all employees.
        """
        self.update_late_checkin_records()



class PayslipLateCheckIn(models.Model):
    _inherit = 'hr.payslip'

    late_check_in_ids = fields.Many2many(
        'late.check.in', string='Late Check-in',
        help='Late check-in records of the employee')

    @api.model
    def get_inputs(self, contracts, date_from, date_to):
        """Function used for writing late check-in record in the payslip input tree."""
        res = super(PayslipLateCheckIn, self).get_inputs(contracts, date_from, date_to)
        
        # Fetch the salary rule for late check-in
        late_check_in_type = self.env.ref('emp_late_deduct.hr_salary_rule_late_check_in')

        # Get late check-in records for the employee within the payslip's date range
        late_check_in_ids = self.env['late.check.in'].search([
            ('employee_id', '=', self.employee_id.id),
            # ✅ Only approved records will be deducted in payroll
            ('state', '=', 'approve'),
            ('date_from', '<=', self.date_to),
            ('date_to', '>=', self.date_from),
        ])

        if late_check_in_ids:
            # Store the late check-ins in the payslip
            self.late_check_in_ids = late_check_in_ids

            # Calculate the total deduction amount (sum of deducted_amount from late check-in records)
            total_deducted_amount = sum(late_check_in_ids.mapped('deducted_amount'))

            # Add the deduction to the payslip input data
            input_data = {
                'name': late_check_in_type.name,
                'code': late_check_in_type.code,
                'amount': total_deducted_amount,
                'contract_id': self.contract_id.id,
            }
            res.append(input_data)

        return res
