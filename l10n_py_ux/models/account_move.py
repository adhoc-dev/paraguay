import base64
import re

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang
from pysifen.de.bindings.de_v150.unidades_medida_v141 import TcUniMed

from ..sifen_cities import find_city
from .l10n_py_edi_connector import DEPARTMENT_CODES

DEFAULT_UNIT_CODE = 77
UNIT_CODES = {unit.value for unit in TcUniMed}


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
        self._l10n_py_check_sifen_posted()
        return super().action_send_edi()

    def action_retry_edi(self):
        self._l10n_py_check_sifen_country()
        return super().action_retry_edi()

    def action_cancel_edi(self):
        self._l10n_py_check_sifen_country()
        return super().action_cancel_edi()

    def _generate_kude(self):
        """pykude prints every amount as whole guaranies: use the report of Odoo for other currencies."""
        self.ensure_one()
        if not self.l10n_py_edi_xml or self.currency_id.name == "PYG":
            return super()._generate_kude()
        pdf, _type = self.env["ir.actions.report"]._render_qweb_pdf("l10n_py_edi_base.action_kude_report", self.ids)
        self.l10n_py_kude_pdf = base64.b64encode(pdf)
        self.l10n_py_kude_filename = f"KUDE_{self.l10n_py_cdc}.pdf"

    def _l10n_py_kude_quantity(self, quantity):
        """With all its decimals, up to the 8 that are sent to SIFEN."""
        decimals = len(f"{quantity:.8f}".rstrip("0").partition(".")[2])
        return formatLang(self.env, quantity, digits=max(decimals, 2))

    def action_preview_kude(self):
        self.ensure_one()
        if self.currency_id.name == "PYG":
            return super().action_preview_kude()
        if not self.l10n_py_edi_xml:
            self.action_preview_xml()
        return self.env.ref("l10n_py_edi_base.action_kude_report").report_action(self)

    def _compute_l10n_py_amount_total_words(self):
        super()._compute_l10n_py_amount_total_words()
        for move in self.filtered("l10n_py_amount_total_words"):
            cents = round(move.amount_total * 100) % 100
            if cents:
                move.l10n_py_amount_total_words += f" con {cents:02d}/100"

    # === Fixes proposed to OCA/l10n-paraguay: remove from here on when they are merged there ===

    def _l10n_py_check_sifen_posted(self):
        if any(move.state != "posted" or not move.l10n_py_invoice_number for move in self):
            raise UserError(self.env._("Only posted invoices with a document number can be sent to SIFEN."))

    def _compute_l10n_py_iva(self):
        super()._compute_l10n_py_iva()
        # The rates are shown rounded, and the total has to be their sum
        for move in self:
            currency = move.currency_id or move.company_id.currency_id
            move.l10n_py_amount_iva_total = currency.round(move.l10n_py_amount_iva_10) + currency.round(
                move.l10n_py_amount_iva_5
            )
            move.l10n_py_base_total = currency.round(move.l10n_py_base_10) + currency.round(move.l10n_py_base_5)

    def _l10n_py_uses_sifen(self):
        self.ensure_one()
        connector = self.env["l10n_py.edi.connector"].sudo().search([("company_id", "=", self.company_id.id)], limit=1)
        return connector.provider_type == "sifen"

    def _l10n_py_is_credit(self):
        """A term due on the invoice date ("Immediate Payment") is still cash."""
        self.ensure_one()
        invoice_date = self.invoice_date or self.date or fields.Date.today()
        if not self.invoice_payment_term_id:
            # Without a term Odoo sets the creation date as due date
            created = self.create_date or fields.Datetime.now()
            invoice_date = max(invoice_date, fields.Datetime.context_timestamp(self, created).date())
        return any(
            line.date_maturity and line.date_maturity > invoice_date
            for line in self.line_ids
            if line.display_type == "payment_term"
        )

    def _prepare_payment_condition(self):
        condition = super()._prepare_payment_condition()
        if not self._l10n_py_uses_sifen():
            return condition
        is_credit = self._l10n_py_is_credit()
        if condition["tipo"] == 1 and is_credit:
            # Due date set by hand, without a payment term
            invoice_date = self.invoice_date or self.date or fields.Date.today()
            return {
                "tipo": 2,
                "credito": {
                    "tipo": 1,
                    "plazo": f"{(self.invoice_date_due - invoice_date).days} días",
                },
            }
        if condition["tipo"] == 2 and not is_credit:
            return {
                "tipo": 1,
                "entregas": [
                    {
                        "tipo": int(self.l10n_py_payment_type or "1"),
                        "monto": str(self.amount_total),
                        "moneda": self.currency_id.name,
                        "cambio": 0,
                    }
                ],
            }
        return condition

    def _prepare_invoice_lines(self):
        items = super()._prepare_invoice_lines()
        if self._l10n_py_uses_sifen():
            lines = self.invoice_line_ids.filtered(lambda line: line.display_type not in ("line_section", "line_note"))
            for item, line in zip(items, lines, strict=True):
                item.update(self._l10n_py_sifen_item_data(line))
        return items

    def _l10n_py_sifen_item_data(self, line):
        """Quantity and tax-included amounts, in the unit of the product.

        The unit price and discount keep 8 decimals: rounding them to the currency
        breaks the total of the item that SIFEN checks.
        """
        product = line.product_id
        quantity = line.quantity
        if product and line.product_uom_id:
            quantity = round(line.product_uom_id._compute_quantity(quantity, product.uom_id, round=False), 8)
        data = {
            "unidadMedida": product.l10n_py_unit_code or DEFAULT_UNIT_CODE,
            "cantidad": quantity,
            "totalItem": line.price_total,
        }
        if quantity:
            gross_total = line.price_total
            if line.discount > 0:
                gross_total = line.tax_ids.compute_all(
                    line.price_unit,
                    currency=line.currency_id,
                    quantity=line.quantity,
                    product=product,
                    partner=self.partner_id,
                )["total_included"]
            data["precioUnitario"] = round(gross_total / quantity, 8)
            data["descuento"] = round((gross_total - line.price_total) / quantity, 8)
        return data

    def _validate_edi_document_type(self):
        errors = super()._validate_edi_document_type()
        if self._l10n_py_uses_sifen():
            errors.extend(self._l10n_py_ux_sifen_errors())
        return errors

    def _l10n_py_ux_sifen_errors(self):
        errors = []
        company = self.company_id
        if not re.fullmatch(r"[0-9A-Z]{1,8}", (company.l10n_py_economic_activity_code or "").strip()):
            errors.append(
                self.env._("Set the economic activity code of the company: up to 8 numbers or uppercase letters.")
            )
        if not (company.l10n_py_economic_activity or "").strip():
            errors.append(self.env._("Set the description of the economic activity of the company."))
        connector_data = self.env["l10n_py.edi.connector"].new({"company_id": company.id})._sifen_prepare_company_data()
        if connector_data["departamentoDescripcion"] not in DEPARTMENT_CODES or not find_city(
            connector_data["departamento"], connector_data["ciudadDescripcion"]
        ):
            errors.append(
                self.env._("The city of the company is not in the SIFEN catalog for its department: check its address.")
            )
        customer = self._prepare_customer_data()
        is_foreign = customer["tipoOperacion"] == "4"
        is_unnamed = self.partner_id.l10n_py_doc_type == "4"
        if (is_foreign or customer["naturalezaReceptor"] == "2") and (
            not customer.get("documentoTipo") or (is_foreign and is_unnamed)
        ):
            errors.append(
                self.env._(
                    "Set the customer as a non-taxpayer with its type of identity document. "
                    "A foreign customer cannot be unnamed."
                )
            )
        # Export invoices already have this check
        if self.currency_id.name != "PYG" and (self.l10n_py_exchange_rate or 0) <= 0 and not self._l10n_py_is_export():
            errors.append(self.env._("An invoice in foreign currency needs an exchange rate greater than zero."))
        for product in self.invoice_line_ids.product_id:
            code = product.l10n_py_unit_code or DEFAULT_UNIT_CODE
            if code not in UNIT_CODES:
                errors.append(
                    self.env._(
                        "The unit of measure code %(code)s of the product %(product)s is not in the SIFEN catalog.",
                        code=code,
                        product=product.name,
                    )
                )
        return errors
