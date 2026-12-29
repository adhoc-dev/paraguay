"""Fixes proposed to OCA/l10n-paraguay: remove this file when they are merged there."""

import re
from datetime import datetime
from decimal import Decimal
from functools import lru_cache
from importlib.metadata import version
from importlib.resources import files

from cryptography.hazmat.primitives.serialization import Encoding, pkcs12
from lxml import etree
from odoo import models
from odoo.tools import parse_version
from pysifen.de.bindings.de_v150.de_types_v150 import TdDesTiTran, TdDtipDocRecValue
from pysifen.de.bindings.de_v150.departamentos_v141 import TDesDepartamento
from zoneinfo import ZoneInfo

from ..sifen_cities import find_city

# Departments whose SIFEN name (dDesDepEmi) is not the name of the state
DEPARTMENT_NAMES = {"ASUNCION": "CAPITAL", "PRESIDENTE HAYES": "PTE. HAYES"}
# SIFEN names, in the order of their codes
DEPARTMENT_CODES = {department.value: code for code, department in enumerate(TDesDepartamento, 1)}
# Selection of the partner to iTipIDRec, and the names of iTipIDRec
IDENTITY_TYPES = {1: 1, 2: 2, 3: 4, 4: 5}
IDENTITY_NAMES = {code: name.value for code, name in enumerate(TdDtipDocRecValue, 1)}
TRANSACTION_TYPES = dict(enumerate(TdDesTiTran, 1))


@lru_cache(maxsize=None)
def sifen_names(schema):
    """Descriptions SIFEN expects for the codes of one of its tables, such as "US Dollar" for USD."""
    root = etree.fromstring(files("pysifen.de").joinpath("schemas", "v150", schema).read_bytes())
    names = {}
    for code in root.iter("{*}enumeration"):
        name = code.findtext(".//{*}CodeName") or code.findtext(".//{*}documentation") or ""
        names[code.get("value")] = name.strip()
    return names


def currency_name(currency):
    # Longest description that the schema allows
    return sifen_names("Monedas_v150.xsd").get(currency.value, currency.value)[:20].strip()


class L10nPyEdiConnector(models.Model):
    _inherit = "l10n_py.edi.connector"

    def _sifen_prepare_company_data(self):
        data = super()._sifen_prepare_company_data()
        department = data["departamentoDescripcion"]
        data["departamentoDescripcion"] = DEPARTMENT_NAMES.get(department, department)
        # The codes 15 to 18 of the states of OCA are not the ones of SIFEN
        data["departamento"] = DEPARTMENT_CODES.get(data["departamentoDescripcion"], data["departamento"])
        city = find_city(data["departamento"], data["ciudadDescripcion"])
        if city:
            data.update(ciudad=city["code"], ciudadDescripcion=city["name"])
            if data["distrito"]:
                data.update(distrito=city["district_code"], distritoDescripcion=city["district_name"])
        data["actividadEconomicaCodigo"] = (data["actividadEconomicaCodigo"] or "").strip()
        return data

    def _sifen_build_rde(self, invoice_data):
        """Optional in the schema, but SIFEN rejects a code without its description."""
        rde = super()._sifen_build_rde(invoice_data)
        operation = rde.DE.gDatGralOpe.gOpeCom
        if operation.iTipTra:
            operation.dDesTipTra = TRANSACTION_TYPES[int(operation.iTipTra)]
        operation.dDesMoneOpe = currency_name(operation.cMoneOpe)
        condition = rde.DE.gDtipDE.gCamCond
        for payment in (condition and condition.gPaConEIni) or []:
            payment.dDMoneTiPag = currency_name(payment.cMoneTiPag)
        for instalment in (condition and condition.gPagCred and condition.gPagCred.gCuotas) or []:
            instalment.dDMoneCuo = currency_name(instalment.cMoneCuo)
        receiver = rde.DE.gDatGralOpe.gDatRec
        country = getattr(receiver.cPaisRec, "value", receiver.cPaisRec)
        receiver.dDesPaisRe = sifen_names("Paises_v100.xsd").get(country, receiver.dDesPaisRe)
        emitter = rde.DE.gDatGralOpe.gEmis
        if emitter.cDisEmi:
            emitter.dDesDisEmi = self._sifen_prepare_company_data().get("distritoDescripcion")
        self._sifen_set_receiver_identity(receiver, invoice_data)
        self._sifen_set_receiver_address(receiver, invoice_data)
        self._sifen_set_vat_totals(rde.DE)
        # OCA sends the date of the invoice, and the term to transmit counts from the signature
        now = datetime.now(ZoneInfo("America/Asuncion"))
        rde.DE.dFecFirma = now.strftime("%Y-%m-%dT%H:%M:%S")
        return rde

    def _sifen_set_vat_totals(self, document):
        """Add up the items without rounding: SIFEN allows a difference of 0.50 at most."""
        totals = document.gTotSub
        vats = [item.gCamIVA for item in document.gDtipDE.gCamItem if item.gCamIVA]
        if not totals or not vats:
            return

        def add_up(field, rate):
            return sum((Decimal(str(getattr(vat, field))) for vat in vats if int(vat.dTasaIVA) == rate), Decimal(0))

        totals.dIVA5, totals.dIVA10 = add_up("dLiqIVAItem", 5), add_up("dLiqIVAItem", 10)
        totals.dTotIVA = totals.dIVA5 + totals.dIVA10
        totals.dBaseGrav5, totals.dBaseGrav10 = add_up("dBasGravIVA", 5), add_up("dBasGravIVA", 10)
        totals.dTBasGraIVA = totals.dBaseGrav5 + totals.dBaseGrav10

    def _sifen_set_receiver_identity(self, receiver, invoice_data):
        """RUC for taxpayers and identity document for the others, also the foreign ones (1335)."""
        customer = invoice_data.get("cliente", {})
        is_foreign = customer.get("tipoOperacion") == "4"
        if not is_foreign and customer.get("naturalezaReceptor", "1") == "1":
            receiver.iTipIDRec = receiver.dDTipIDRec = receiver.dNumIDRec = None
            return
        receiver.iNatRec = "2"
        receiver.iTiContRec = receiver.dRucRec = receiver.dDVRec = None
        document_type = customer.get("documentoTipo")
        if not document_type:
            receiver.iTipIDRec = receiver.dDTipIDRec = receiver.dNumIDRec = None
        elif not customer.get("documentoTipoDescripcion"):
            # With a description the type is already the one of SIFEN
            document_type = IDENTITY_TYPES[document_type]
            receiver.iTipIDRec = str(document_type)
            receiver.dDTipIDRec = IDENTITY_NAMES[document_type]

    def _sifen_set_receiver_address(self, receiver, invoice_data):
        """An address needs its number and, in Paraguay, its department and city (1330, 1324, 1327)."""
        customer = invoice_data.get("cliente", {})
        number = re.search(r"\d{1,6}", str(customer.get("numeroCasa") or ""))
        receiver.dNumCasRec = int(number.group()) if number else 0
        if customer.get("tipoOperacion") == "4":
            return
        department = self._sifen_norm(customer.get("departamentoDescripcion"))
        department = DEPARTMENT_NAMES.get(department, department)
        code = DEPARTMENT_CODES.get(department)
        city = find_city(code, customer.get("ciudadDescripcion"))
        if city and customer.get("direccion") not in (None, "", "N/A"):
            receiver.cDepRec, receiver.dDesDepRec = code, department
            receiver.cCiuRec, receiver.dDesCiuRec = city["code"], city["name"]
        elif invoice_data.get("tipoDocumento") != 7:
            # Optional but in remission notes: better without address than rejected
            receiver.dDirRec = receiver.dNumCasRec = None
            receiver.cDepRec = receiver.dDesDepRec = receiver.cCiuRec = receiver.dDesCiuRec = None

    def _sifen_get_transmissao_de(self):
        transmissao = super()._sifen_get_transmissao_de()
        transmissao._sign_xml = self._sifen_sign_rde
        return transmissao

    def _sifen_sign_rde(self, xml_de, doc_id):
        """Sign with ``<Signature xmlns="...xmldsig#">``: SIFEN forbids the ``ds:`` prefix of pysifen."""
        # Optional extra of pysifen, which also imports it only to sign
        from signxml import CanonicalizationMethod, SignatureReference, XMLSigner, methods, namespaces

        pkcs12_data, password = self._sifen_get_pkcs12()
        key, certificate, _chain = pkcs12.load_key_and_certificates(pkcs12_data, password.encode())
        signer = XMLSigner(
            method=methods.enveloped,
            signature_algorithm="rsa-sha256",
            digest_algorithm="sha256",
            c14n_algorithm="http://www.w3.org/TR/2001/REC-xml-c14n-20010315",
        )
        signer.namespaces = {None: namespaces.ds}
        # Old signxml signs an xmlns that is not in the document; version 5 deprecates this
        if parse_version(version("signxml")) < parse_version("5"):
            signer.excise_empty_xmlns_declarations = True
        signed = signer.sign(
            etree.fromstring(xml_de.encode()),
            key=key,
            cert=certificate.public_bytes(Encoding.PEM).decode(),
            # The manual asks for another algorithm in the Transform (0140)
            reference_uri=[
                SignatureReference(
                    URI=f"#{doc_id}",
                    c14n_method=CanonicalizationMethod.EXCLUSIVE_XML_CANONICALIZATION_1_0,
                )
            ],
        )
        return etree.tostring(signed, encoding="unicode")
