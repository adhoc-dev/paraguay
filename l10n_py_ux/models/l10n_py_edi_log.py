from odoo import api, fields, models


class L10nPyEdiLog(models.Model):
    _inherit = "l10n_py.edi.log"

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        index=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            document = self.env["account.move"].browse(vals.get("document_id"))
            if document.company_id:
                vals["company_id"] = document.company_id.id
        return super().create(vals_list)

    def write(self, vals):
        document = self.env["account.move"].browse(vals.get("document_id"))
        if document.company_id and "company_id" not in vals:
            vals = dict(vals, company_id=document.company_id.id)
        return super().write(vals)
