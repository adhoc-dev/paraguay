from datetime import date, timedelta

from odoo import Command
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged


@tagged("post_install", "-at_install")
class TestMultiCountry(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_chart_template("generic_coa")
    def setUpClass(cls):
        super().setUpClass()
        # saas_client_account refuses a company currency other than its country's
        cls.env = cls.env(context=dict(cls.env.context, skip_currency_constraint=True))
        country_us = cls.env.ref("base.us")
        cls.company_data_us = cls.setup_other_company(
            name="Company US", country_id=country_us.id, currency_id=country_us.currency_id.id
        )
        cls.company_us = cls.company_data_us["company"]
        cls.company_us.account_fiscal_country_id = country_us
        country_py = cls.env.ref("base.py")
        cls.company_data_py = cls.setup_other_company(
            name="Company PY", country_id=country_py.id, currency_id=country_py.currency_id.id
        )
        cls.company_py = cls.company_data_py["company"]
        cls.company_py.account_fiscal_country_id = country_py
        today = date.today()
        cls.authorization_py = cls.env["account.authorization"].create(
            {
                "name": "99001122",
                "date_from": today - timedelta(days=10),
                "date_to": today + timedelta(days=355),
                "invoice_number_from": 1,
                "invoice_number_to": 10000,
                "establishment": "001",
                "expedition_point": "001",
                "l10n_latam_document_type_id": cls.env.ref("l10n_py_account.dc_py_f").id,
                "company_id": cls.company_py.id,
            }
        )

    def _create_invoice(self, company_data):
        return self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "company_id": company_data["company"].id,
                "journal_id": company_data["default_journal_sale"].id,
                "partner_id": self.partner_a.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Line",
                            "price_unit": 100.0,
                            "account_id": company_data["default_account_revenue"].id,
                            "tax_ids": [],
                        }
                    )
                ],
            }
        )

    def test_new_company_has_no_default_country(self):
        company = self.env["res.company"].create({"name": "Company without country"})
        self.assertFalse(company.country_id)

    def test_company_keeps_its_partner_country(self):
        country_ar = self.env.ref("base.ar")
        partner = self.env["res.partner"].create({"name": "Company AR", "country_id": country_ar.id})
        company = self.env["res.company"].create(
            {
                "name": "Company AR",
                "partner_id": partner.id,
                "currency_id": country_ar.currency_id.id,
                "tax_calculation_rounding_method": "round_globally",
            }
        )
        self.assertEqual(company.country_id, country_ar)
        self.assertEqual(partner.country_id, country_ar)

    def test_foreign_invoice_stays_out_of_sifen(self):
        invoice = self._create_invoice(self.company_data_us)
        invoice.action_post()
        self.assertFalse(invoice.l10n_py_edi_status)
        for action in (invoice.action_send_edi, invoice.action_retry_edi, invoice.action_cancel_edi):
            with self.assertRaises(UserError):
                action()
        kude = self.env.ref("l10n_py_edi_base.action_kude_report")
        self.assertFalse(kude.get_valid_action_reports("account.move", invoice.ids))

    def test_paraguayan_invoice_goes_to_sifen(self):
        invoice = self._create_invoice(self.company_data_py)
        invoice.l10n_py_authorization_id = self.authorization_py
        invoice.action_post()
        kude = self.env.ref("l10n_py_edi_base.action_kude_report")
        self.assertEqual(kude.get_valid_action_reports("account.move", invoice.ids), kude.ids)
        self.assertEqual(invoice.l10n_py_edi_status, "to_send")

    def test_user_does_not_see_other_company_edi_records(self):
        company_py = self.company_py
        connector = self.env["l10n_py.edi.connector"].create(
            {"name": "SIFEN PY", "company_id": company_py.id, "provider_type": "sifen"}
        )
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "company_id": company_py.id,
                "journal_id": self.company_data_py["default_journal_sale"].id,
                "partner_id": self.partner_a.id,
            }
        )
        log = self.env["l10n_py.edi.log"].create(
            {"operation_type": "send", "provider": "sifen", "document_id": invoice.id}
        )
        self.assertEqual(log.company_id, company_py)
        inutilization = self.env["l10n_py.number.inutilization"].create(
            {"authorization_id": self.authorization_py.id, "number_from": 9990, "number_to": 10000, "motive": "Test"}
        )
        associated_document = self.env["l10n_py.associated.document"].create(
            {"move_id": invoice.id, "association_type": "1", "cdc": "0" * 44}
        )

        user_us = new_test_user(
            self.env,
            login="user_us",
            groups="account.group_account_manager",
            company_id=self.company_us.id,
            company_ids=[Command.set(self.company_us.ids)],
        )
        self.assertFalse(connector.with_user(user_us).search([("id", "=", connector.id)]))
        self.assertFalse(log.with_user(user_us).search([("id", "=", log.id)]))
        self.assertFalse(inutilization.with_user(user_us).search([("id", "=", inutilization.id)]))
        self.assertFalse(self.authorization_py.with_user(user_us).search([("id", "=", self.authorization_py.id)]))
        self.assertFalse(associated_document.with_user(user_us).search([("id", "=", associated_document.id)]))
