from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMultiCountry(TransactionCase):
    def test_new_company_has_no_default_country(self):
        company = self.env["res.company"].create({"name": "Company without country"})
        self.assertFalse(company.country_id)
