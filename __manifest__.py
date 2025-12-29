# -*- coding: utf-8 -*-
{
    'name': "Employee Late Check-in Deduction",

    'summary': "For late check ins custom days salary will be auto deduct from playslip",

    'description': """
For late check ins custom days salary will be auto deduct from playslip
    """,

    'author': "Ibrahim Khalil Ullah",
    'website': "https://ibrahim-995.github.io",

    'category': 'HR',
    'version': '0.1',

    'depends': ['base', 'hr','hr_attendance','hr_payroll_community'],

    # always loaded
    'data': [
        'security/ir.model.access.csv',
        'views/res_config_settings.xml',
        'views/late_check_in.xml',
        'data/ir_cron_late_checkin.xml',
        'data/salary_rule.xml',
        'views/hr_payslip_views.xml',
    ],
    # only loaded in demonstration mode
    'demo': [
        'demo/demo.xml',
    ],
}

