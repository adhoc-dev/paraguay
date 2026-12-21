from odoo import models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = "account.move"

    def action_post(self):
        res = super().action_post()
        # l10n_py_edi_base marks every customer invoice to be sent, whatever its company's country
        self.filtered(lambda move: move.country_code != "PY").l10n_py_edi_status = False
        return res

    def _l10n_py_check_sifen_country(self):
        not_py = self.filtered(lambda move: move.country_code != "PY")
        if not_py:
            raise UserError(
                self.env._(
                    "Only invoices of a company whose fiscal country is Paraguay can be sent to SIFEN: %s",
                    ", ".join(not_py.mapped("display_name")),
                )
            )

    def action_send_edi(self):
        self._l10n_py_check_sifen_country()
        return super().action_send_edi()

    def action_retry_edi(self):
        self._l10n_py_check_sifen_country()
        return super().action_retry_edi()

    def action_cancel_edi(self):
        self._l10n_py_check_sifen_country()
        return super().action_cancel_edi()
