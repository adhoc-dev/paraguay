from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestRuc(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ruc_type = cls.env.ref("l10n_py_base.it_ruc")
        cls.partner_vals = {
            "name": "Partner PY",
            "country_id": cls.env.ref("base.py").id,
            "l10n_latam_identification_type_id": cls.ruc_type.id,
        }

    def test_ruc_without_hyphen_keeps_check_digit(self):
        partner = self.env["res.partner"].create(dict(self.partner_vals, vat="800280610"))
        self.assertEqual(partner.vat, "80028061-0")
        self.assertEqual(partner.l10n_py_ruc, "80028061")

        partner.write({"vat": "800280610"})
        self.assertEqual(partner.vat, "80028061-0")

        onchange = self.env["res.partner"].new(dict(self.partner_vals, vat="800280610"))
        onchange._onchange_vat_l10n_py()
        self.assertEqual(onchange.vat, "80028061-0")

    def test_ruc_base_without_hyphen_unchanged(self):
        partner = self.env["res.partner"].create(dict(self.partner_vals, vat="80012345"))
        self.assertEqual(partner.vat, "80012345-0")

    def test_check_digit_follows_ruc(self):
        """The check digit is right however the RUC is written, also when importing both fields."""
        both = {"vat": "80012345-0", "l10n_py_ruc": "80012345"}
        partner = self.env["res.partner"].create({**self.partner_vals, **both})
        self.assertEqual(partner.l10n_py_ruc_dv, "0")
        for vals in (both, {"l10n_py_ruc": "80012345"}):
            partner = self.env["res.partner"].create(dict(self.partner_vals, vat="80009401-8"))
            self.assertEqual(partner.l10n_py_ruc_dv, "8")
            partner.write(vals)
            self.assertEqual(partner.l10n_py_ruc_dv, "0")
