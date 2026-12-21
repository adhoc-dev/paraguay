from odoo import api, models

# A RUC base has at most 8 digits, so 9 digits without a hyphen are base and check digit
RUC_WITH_CHECK_DIGIT_LENGTH = 9


class ResPartner(models.Model):
    _inherit = "res.partner"

    @api.model
    def _l10n_py_split_ruc(self, vat):
        vat = (vat or "").strip()
        if "-" not in vat and vat.isdigit() and len(vat) == RUC_WITH_CHECK_DIGIT_LENGTH:
            return f"{vat[:-1]}-{vat[-1]}"
        return vat

    def _format_vat_py(self, vals):
        ruc_type = self.env.ref("l10n_py_base.it_ruc", raise_if_not_found=False)
        if ruc_type and vals.get("vat") and vals.get("l10n_latam_identification_type_id") == ruc_type.id:
            vals["vat"] = self._l10n_py_split_ruc(vals["vat"])
        return super()._format_vat_py(vals)

    @api.onchange("vat")
    def _onchange_vat_l10n_py(self):
        ruc_type = self.env.ref("l10n_py_base.it_ruc", raise_if_not_found=False)
        if ruc_type and self.l10n_latam_identification_type_id == ruc_type and self.vat:
            self.vat = self._l10n_py_split_ruc(self.vat)
        return super()._onchange_vat_l10n_py()
