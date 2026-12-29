import base64
from datetime import timedelta

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from lxml import etree
from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.l10n_py_ux.sifen_cities import ALIASES, find_city
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import is_signature_valid


@tagged("post_install", "-at_install")
class TestSifenFixes(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_chart_template("generic_coa")
    def setUpClass(cls):
        super().setUpClass()
        # saas_client_account refuses a company currency other than its country's
        cls.env = cls.env(context=dict(cls.env.context, skip_currency_constraint=True))
        country_py = cls.env.ref("base.py")
        country_py.currency_id.active = True
        cls.data_py = cls.setup_other_company(
            name="Company PY", country_id=country_py.id, currency_id=country_py.currency_id.id
        )
        cls.company_py = cls.data_py["company"]
        cls.company_py.write(
            {
                "account_fiscal_country_id": country_py.id,
                "l10n_py_economic_activity_code": "46900",
                "l10n_py_economic_activity": "Comercio al por mayor",
                "state_id": cls.env.ref("l10n_py_base.state_py_asuncion").id,
                "city": "Asunción",
            }
        )
        cls.connector = cls.env["l10n_py.edi.connector"].create(
            {"name": "SIFEN", "company_id": cls.company_py.id, "provider_type": "sifen"}
        )
        tax_group = cls.env["account.tax.group"].create(
            {"name": "IVA", "company_id": cls.company_py.id, "country_id": country_py.id}
        )
        cls.tax_10, cls.tax_5 = (
            cls.env["account.tax"].create(
                {
                    "name": f"IVA {rate}",
                    "amount": rate,
                    "type_tax_use": "sale",
                    "company_id": cls.company_py.id,
                    "country_id": country_py.id,
                    "tax_group_id": tax_group.id,
                    "l10n_py_iva_affectation": "1",
                }
            )
            for rate in (10, 5)
        )
        cls.product = cls.env["product.product"].create({"name": "Harina", "l10n_py_unit_code": 83})

    def _create_invoice(self, *lines, **vals):
        return self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "company_id": self.company_py.id,
                "journal_id": self.data_py["default_journal_sale"].id,
                "partner_id": self.partner_a.id,
                "invoice_date": fields.Date.today(),
                "invoice_payment_term_id": False,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "account_id": self.data_py["default_account_revenue"].id,
                            "tax_ids": [Command.set((line.pop("tax", None) or self.tax_10).ids)],
                            **line,
                        }
                    )
                    for line in lines
                ],
                **vals,
            }
        )

    def test_item_amounts(self):
        invoice = self._create_invoice(
            {"quantity": 1, "price_unit": 1500, "discount": 99.9},
            {"quantity": 2, "price_unit": 12000, "product_uom_id": self.env.ref("uom.product_uom_dozen").id},
        )
        discounted, dozens = invoice._prepare_invoice_lines()
        # The price doesn't carry the rounding of the discounted total
        self.assertEqual(discounted["precioUnitario"], 1650)
        self.assertEqual(discounted["descuento"], 1650 - discounted["totalItem"])
        self.assertEqual(
            (dozens["unidadMedida"], dozens["cantidad"], dozens["precioUnitario"], dozens["descuento"]),
            (83, 24, 1100, 0),
        )

    def test_vat_total_adds_up_the_rounded_rates(self):
        invoice = self._create_invoice({"price_unit": 914}, {"price_unit": 969, "tax": self.tax_5})
        self.assertEqual((invoice.l10n_py_amount_iva_10, invoice.l10n_py_amount_iva_5), (91, 48))
        self.assertEqual(invoice.l10n_py_amount_iva_total, 139)

    def test_vat_totals_add_up_the_items(self):
        """Rounding each rate would send 1883 as base, and SIFEN gets 1882.21 from the items."""
        self.company_py.write({"l10n_py_ruc": "80012345", "l10n_py_dv": "0"})
        invoice = self._create_invoice({"price_unit": 914}, {"price_unit": 969, "tax": self.tax_5})
        totals = self.connector._sifen_build_rde(invoice._prepare_edi_document_data()).DE.gTotSub
        self.assertEqual([str(totals.dBaseGrav5), str(totals.dBaseGrav10)], ["968.57", "913.64"])
        self.assertEqual([str(totals.dTBasGraIVA), str(totals.dTotIVA)], ["1882.21", "139.79"])

    def test_immediate_payment_is_cash(self):
        for term, expected in (("immediate", 1), ("30days", 2)):
            invoice = self._create_invoice(
                {"price_unit": 1000},
                invoice_payment_term_id=self.env.ref(f"account.account_payment_term_{term}").id,
            )
            self.assertEqual(invoice._prepare_payment_condition()["tipo"], expected)
            kude, _type = self.env["ir.actions.report"]._render_qweb_html(
                "l10n_py_edi_base.kude_report_template", invoice.ids
            )
            self.assertRegex(kude.decode(), r"Cond\. Venta: </strong>\s*" + ("Contado", "Crédito")[expected - 1])

    def test_due_date_without_term_is_credit(self):
        today = fields.Date.today()
        invoice = self._create_invoice({"price_unit": 1000}, invoice_date_due=today + timedelta(days=30))
        condition = invoice._prepare_payment_condition()
        self.assertEqual((condition["tipo"], condition["credito"]["plazo"]), (2, "30 días"))
        # Odoo sets today as the due date of a backdated invoice
        invoice = self._create_invoice({"price_unit": 1000}, invoice_date=today - timedelta(days=2))
        self.assertEqual(invoice._prepare_payment_condition()["tipo"], 1)

    def test_kude_in_foreign_currency(self):
        invoice = self._create_invoice({"price_unit": 251.25}, currency_id=self.env.ref("base.USD").id)
        invoice.write({"l10n_py_edi_xml": base64.b64encode(b"<rDE/>"), "l10n_py_cdc": "1" * 44})
        self.assertTrue(invoice.l10n_py_amount_total_words.endswith("americanos con 38/100"))
        # In test mode the report is HTML
        invoice._generate_kude()
        kude = base64.b64decode(invoice.l10n_py_kude_pdf).decode()
        self.assertIn("276.38", kude)
        # Price of the item, with taxes
        self.assertRegex(kude, r"276\.38[\s\S]*276\.38[\s\S]*Total Operaci")
        self.assertNotIn("Gs.", kude)
        self.assertEqual(invoice._l10n_py_kude_quantity(0.125), "0.125")
        self.assertEqual(invoice._l10n_py_kude_quantity(2), "2.00")

    def test_validations(self):
        invoice = self._create_invoice({"price_unit": 1000})
        with self.assertRaisesRegex(UserError, "posted"):
            invoice.action_send_edi()
        self.assertFalse(invoice._l10n_py_ux_sifen_errors())
        invoice.currency_id = self.env.ref("base.USD")
        invoice.l10n_py_exchange_rate = 0
        self.company_py.l10n_py_economic_activity_code = False
        self.product.l10n_py_unit_code = 4242
        self.company_py.state_id = self.env.ref("l10n_py_base.state_py_central")
        self.assertEqual(len(invoice._l10n_py_ux_sifen_errors()), 4)
        # Only SIFEN needs this data
        self.connector.unlink()
        self.assertFalse(invoice._validate_edi_document_type())

    def test_codes_with_description(self):
        self.company_py.write({"l10n_py_ruc": "80012345", "l10n_py_dv": "0"})
        invoice = self._create_invoice({"price_unit": 1000}, l10n_py_transaction_type="9")
        data = invoice._prepare_edi_document_data()
        data["cliente"].update(
            direccion="Calle Palma 123",
            numeroCasa="123",
            tipoOperacion="1",
            departamento=16,
            departamentoDescripcion="PRESIDENTE HAYES",
            ciudad=1502,
            ciudadDescripcion="Benjamín Aceval",
        )
        general = self.connector._sifen_build_rde(data).DE.gDatGralOpe
        self.assertEqual(general.gOpeCom.dDesTipTra.value, "Anticipo")
        self.assertEqual((general.gDatRec.cDepRec, general.gDatRec.dDesDepRec), (15, "PTE. HAYES"))
        city = find_city(15, "Benjamín Aceval")
        self.assertEqual((general.gDatRec.cCiuRec, general.gDatRec.dDesCiuRec), (city["code"], city["name"]))
        self.assertEqual((general.gEmis.cCiuEmi, general.gEmis.dDesCiuEmi), (1, "ASUNCION (DISTRITO)"))
        self.assertEqual((general.gDatRec.dDirRec, general.gDatRec.dNumCasRec), ("Calle Palma 123", 123))
        # An unknown city leaves out the whole address
        data["cliente"]["ciudadDescripcion"] = "Ciudad Inventada"
        receiver = self.connector._sifen_build_rde(data).DE.gDatGralOpe.gDatRec
        self.assertFalse(receiver.dDirRec or receiver.dNumCasRec or receiver.cDepRec or receiver.cCiuRec)

    def test_city_aliases(self):
        """Cities that l10n_py_base writes in another way."""
        for (department, name), code in ALIASES.items():
            self.assertEqual(find_city(department, name)["code"], code)
        self.assertEqual(find_city(11, "Itakyry")["name"], "ITAQUYRY")

    def test_currency_and_country_names(self):
        """The names are the ones of the SIFEN tables, not the ones of Odoo."""
        self.company_py.write({"l10n_py_ruc": "80012345", "l10n_py_dv": "0"})
        invoice = self._create_invoice({"price_unit": 100}, currency_id=self.env.ref("base.USD").id)
        invoice.l10n_py_exchange_rate = 7300
        data = invoice._prepare_edi_document_data()
        data["cliente"].update(pais="USA", paisDescripcion="United States")
        document = self.connector._sifen_build_rde(data).DE
        self.assertEqual(document.gDatGralOpe.gOpeCom.dDesMoneOpe, "US Dollar")
        self.assertEqual(document.gDatGralOpe.gDatRec.dDesPaisRe, "Estados Unidos de América")
        data["condicion"] = {"tipo": 1, "entregas": [{"tipo": 1, "monto": 100, "moneda": "BRL"}]}
        payment = self.connector._sifen_build_rde(data).DE.gDtipDE.gCamCond.gPaConEIni[0]
        self.assertEqual(payment.dDMoneTiPag, "Brazilian Real")

    def test_receiver_identity(self):
        """Consumers and foreign customers send their identity document."""
        self.company_py.write({"l10n_py_ruc": "80012345", "l10n_py_dv": "0"})
        invoice = self._create_invoice({"price_unit": 1000})
        invoice.partner_id.write(
            {
                "country_id": self.env.ref("base.py").id,
                "l10n_py_taxpayer_type": "2",
                "l10n_py_doc_type": "3",
                "l10n_py_doc_number": "1234567",
            }
        )
        data = invoice._prepare_edi_document_data()
        receiver = self.connector._sifen_build_rde(data).DE.gDatGralOpe.gDatRec
        self.assertEqual((receiver.iTipIDRec, receiver.dDTipIDRec), ("4", "Carnet de residencia"))
        self.assertEqual((receiver.dNumIDRec, receiver.iTiContRec), ("1234567", None))
        invoice.partner_id.write({"country_id": self.env.ref("base.us").id, "l10n_py_doc_type": "2"})
        receiver = self.connector._sifen_build_rde(invoice._prepare_edi_document_data()).DE.gDatGralOpe.gDatRec
        self.assertEqual((receiver.iNatRec, receiver.iTiOpe), ("2", "4"))
        self.assertEqual((receiver.iTipIDRec, receiver.dDTipIDRec, receiver.dNumIDRec), ("2", "Pasaporte", "1234567"))
        self.assertFalse(receiver.iTiContRec or receiver.dRucRec)
        self.assertTrue(receiver.dDirRec)
        self.assertNotIn("non-taxpayer", "".join(invoice._validate_edi_document_type()))
        for values in ({"l10n_py_doc_type": "4"}, {"l10n_py_taxpayer_type": False}):
            invoice.partner_id.write(values)
            self.assertIn("non-taxpayer", "".join(invoice._validate_edi_document_type()))

    def test_signature_without_prefix(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "SIFEN test")])
        now = fields.Datetime.now()
        usage = dict.fromkeys(
            (
                "key_encipherment",
                "data_encipherment",
                "key_agreement",
                "key_cert_sign",
                "crl_sign",
                "encipher_only",
                "decipher_only",
            ),
            False,
        )
        certificate = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=2))
            .not_valid_after(now + timedelta(days=2))
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=True, **usage), critical=True)
            .sign(key, hashes.SHA256())
        )
        self.patch(
            type(self.connector),
            "_sifen_get_pkcs12",
            lambda connector: (
                pkcs12.serialize_key_and_certificates(
                    b"test", key, certificate, None, serialization.BestAvailableEncryption(b"test")
                ),
                "test",
            ),
        )
        signed = self.connector._sifen_get_transmissao_de()._sign_xml('<rDE xmlns="urn:x"><DE Id="A1"/></rDE>', "A1")
        root = etree.fromstring(signed)
        self.assertEqual({element.prefix for element in root.iter()}, {None})
        self.assertEqual(
            [element.get("Algorithm") for element in root.iter("{*}Transform")],
            [
                "http://www.w3.org/2000/09/xmldsig#enveloped-signature",
                "http://www.w3.org/2001/10/xml-exc-c14n#",
            ],
        )
        self.assertTrue(is_signature_valid(root))
