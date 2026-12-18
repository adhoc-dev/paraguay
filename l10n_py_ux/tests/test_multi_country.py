from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMultiCountry(TransactionCase):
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
