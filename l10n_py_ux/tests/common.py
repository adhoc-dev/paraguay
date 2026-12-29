import base64
import hashlib
from copy import deepcopy

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from lxml import etree


def is_signature_valid(root):
    """Verify the document as it is read back: signxml accepts its own wrong signatures."""

    def canonicalize(node, exclusive):
        copy = etree.Element(node.tag, node.attrib, nsmap=node.nsmap)
        copy.extend(deepcopy(node)[:])
        return etree.tostring(copy, method="c14n", exclusive=exclusive)

    digest = hashlib.sha256(canonicalize(root.find("{*}DE"), True)).digest()
    certificate = x509.load_der_x509_certificate(base64.b64decode(root.findtext(".//{*}X509Certificate")))
    certificate.public_key().verify(
        base64.b64decode(root.findtext(".//{*}SignatureValue")),
        canonicalize(root.find(".//{*}SignedInfo"), False),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return digest == base64.b64decode(root.findtext(".//{*}DigestValue"))
