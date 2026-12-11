"""HTTPS front door: https://chotuu.local (port 443) -> React dev server on 127.0.0.1:3000.

Chrome now upgrades typed http:// addresses to https://, so the phone needs real TLS. Certificates come
from a small private CA created on first run (data/certs). Installing ca.crt on a phone makes Chrome
trust Chotuu with no warning. Gateway traffic is relayed from 127.0.0.2 so the backend can tell
"came through the gateway (phone)" apart from "this PC" (127.0.0.1)."""

import asyncio
import datetime
import ipaddress
import logging
import ssl
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

logger = logging.getLogger(__name__)

CERT_DIR = Path(__file__).parent.parent.parent / "data" / "certs"
CA_CERT, CA_KEY = CERT_DIR / "chotuu-ca.crt", CERT_DIR / "chotuu-ca.key"
SERVER_CERT, SERVER_KEY = CERT_DIR / "server.crt", CERT_DIR / "server.key"
GATEWAY_PORT = 443
UPSTREAM = ("127.0.0.1", 3000)
RELAY_SOURCE = "127.0.0.2"  # marks gateway traffic; backend treats it as NOT this PC
SERVER_DAYS = 397  # browsers reject longer-lived server certificates


def _write_key(path: Path, key):
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))


def _ensure_ca():
    if CA_CERT.exists() and CA_KEY.exists():
        return (x509.load_pem_x509_certificate(CA_CERT.read_bytes()),
                serialization.load_pem_private_key(CA_KEY.read_bytes(), None))
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Chotuu Local CA"),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Chotuu (local server)")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                         content_commitment=False, key_encipherment=False, data_encipherment=False,
                                         key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            # A phone that trusts this CA must not let it vouch for real websites — only Chotuu's own names
            .add_extension(x509.NameConstraints(permitted_subtrees=[
                x509.DNSName("chotuu.local"), x509.DNSName("localhost"),
                *[x509.IPAddress(ipaddress.ip_network(n)) for n in
                  ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")],
            ], excluded_subtrees=None), critical=True)
            .sign(key, hashes.SHA256()))
    CA_CERT.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    _write_key(CA_KEY, key)
    logger.info("🔐 Created Chotuu local certificate authority")
    return cert, key


def ensure_certs(lan_ip: str):
    """Server cert for chotuu.local (+ current LAN IP); reissued when expiring or the IP changed"""
    CERT_DIR.mkdir(parents=True, exist_ok=True)
    ca_cert, ca_key = _ensure_ca()
    wanted_ips = {"127.0.0.1", lan_ip}
    if SERVER_CERT.exists() and SERVER_KEY.exists():
        cert = x509.load_pem_x509_certificate(SERVER_CERT.read_bytes())
        sans = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        have_ips = {str(ip) for ip in sans.get_values_for_type(x509.IPAddress)}
        fresh = cert.not_valid_after_utc - datetime.datetime.now(datetime.timezone.utc) > datetime.timedelta(days=30)
        if fresh and wanted_ips <= have_ips:
            return
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime.now(datetime.timezone.utc)
    san = x509.SubjectAlternativeName(
        [x509.DNSName("chotuu.local"), x509.DNSName("localhost")]
        + [x509.IPAddress(ipaddress.ip_address(ip)) for ip in sorted(wanted_ips)])
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "chotuu.local")]))
            .issuer_name(ca_cert.subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=SERVER_DAYS))
            .add_extension(san, critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
            .sign(ca_key, hashes.SHA256()))
    SERVER_CERT.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + CA_CERT.read_bytes())  # full chain
    _write_key(SERVER_KEY, key)
    logger.info(f"🔐 Issued HTTPS certificate for chotuu.local / {lan_ip}")


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, asyncio.IncompleteReadError, OSError):
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


async def _handle(client_reader, client_writer):
    try:
        up_reader, up_writer = await asyncio.open_connection(*UPSTREAM, local_addr=(RELAY_SOURCE, 0))
    except OSError as e:
        logger.warning(f"🔐 Gateway can't reach the app on port {UPSTREAM[1]}: {e}")
        client_writer.close()
        return
    await asyncio.gather(_pipe(client_reader, up_writer), _pipe(up_reader, client_writer))


async def start(lan_ip: str):
    await asyncio.to_thread(ensure_certs, lan_ip)
    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    ctx.load_cert_chain(SERVER_CERT, SERVER_KEY)
    server = await asyncio.start_server(_handle, host="0.0.0.0", port=GATEWAY_PORT, ssl=ctx)
    logger.info(f"🔐 HTTPS gateway on https://chotuu.local (port {GATEWAY_PORT}) -> app on {UPSTREAM[1]}")
    return server
