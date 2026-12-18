from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    # l10n_py_base defaults every new company to Paraguay, which breaks multi-country databases
    country_id = fields.Many2one(default=False)
