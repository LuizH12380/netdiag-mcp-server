"""Certificados de teste gerados em memória (nenhuma chave fica versionada no repo)."""

from __future__ import annotations

import datetime as dt
import ipaddress
import socket
import ssl
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

UTC = dt.UTC


@dataclass
class TestCertificate:
    cert: x509.Certificate
    key: ec.EllipticCurvePrivateKey
    ca: x509.Certificate

    @property
    def der(self) -> bytes:
        return self.cert.public_bytes(serialization.Encoding.DER)

    def write(self, directory: Path) -> tuple[Path, Path, Path]:
        """Grava cert, chave e CA em PEM e devolve os três caminhos."""
        cert_path = directory / "server.pem"
        key_path = directory / "server.key"
        ca_path = directory / "ca.pem"
        cert_path.write_bytes(self.cert.public_bytes(serialization.Encoding.PEM))
        key_path.write_bytes(
            self.key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        ca_path.write_bytes(self.ca.public_bytes(serialization.Encoding.PEM))
        return cert_path, key_path, ca_path


def _name(common_name: str, org: str | None = None) -> x509.Name:
    attrs = [x509.NameAttribute(NameOID.COMMON_NAME, common_name)]
    if org:
        attrs.insert(0, x509.NameAttribute(NameOID.ORGANIZATION_NAME, org))
    return x509.Name(attrs)


def make_certificate(
    *,
    common_name: str = "pinned.test",
    dns_names: tuple[str, ...] = ("pinned.test", "www.pinned.test"),
    ip_addresses: tuple[str, ...] = ("127.0.0.1",),
    not_before: dt.datetime | None = None,
    not_after: dt.datetime | None = None,
    serial: int = 0x1234ABCD,
) -> TestCertificate:
    """Gera uma CA de teste e um certificado de servidor assinado por ela."""
    now = dt.datetime.now(UTC)
    not_before = not_before or now - dt.timedelta(days=1)
    not_after = not_after or now + dt.timedelta(days=30)

    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = _name("Netdiag Test CA", "Netdiag Tests")
    ca = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(1)
        .not_valid_before(now - dt.timedelta(days=3650))
        .not_valid_after(now + dt.timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False
        )
        .sign(ca_key, hashes.SHA256())
    )

    key = ec.generate_private_key(ec.SECP256R1())
    sans: list[x509.GeneralName] = [x509.DNSName(n) for n in dns_names]
    sans += [x509.IPAddress(ipaddress.ip_address(a)) for a in ip_addresses]
    builder = (
        x509.CertificateBuilder()
        .subject_name(_name(common_name))
        .issuer_name(ca_name)
        .public_key(key.public_key())
        .serial_number(serial)
        .not_valid_before(not_before)
        .not_valid_after(not_after)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
    )
    if sans:
        builder = builder.add_extension(x509.SubjectAlternativeName(sans), critical=False)
    cert = builder.sign(ca_key, hashes.SHA256())
    return TestCertificate(cert=cert, key=key, ca=ca)


@dataclass
class TlsServer:
    port: int
    ca_path: Path
    server_names: list[str | None]
    requests: list[bytes]


@contextmanager
def tls_server(
    certificate: TestCertificate, directory: Path, *, http_response: bytes | None = None
) -> Iterator[TlsServer]:
    """Servidor TLS local em 127.0.0.1 que registra o SNI recebido.

    Com `http_response`, lê a requisição e responde com esses bytes (guardando a
    requisição em `requests`); sem ele, só completa o handshake e fecha.
    """
    cert_path, key_path, ca_path = certificate.write(directory)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_path, key_path)
    names: list[str | None] = []
    requests: list[bytes] = []

    def _sni(_sock, server_name, _ctx):
        names.append(server_name)

    context.sni_callback = _sni
    listener = socket.create_server(("127.0.0.1", 0))
    listener.settimeout(5)
    stop = threading.Event()

    def _serve() -> None:
        while not stop.is_set():
            try:
                raw, _ = listener.accept()
            except OSError:
                return
            try:
                with context.wrap_socket(raw, server_side=True) as conn:
                    if http_response is not None:
                        data = b""
                        while b"\r\n\r\n" not in data:
                            chunk = conn.recv(4096)
                            if not chunk:
                                break
                            data += chunk
                        requests.append(data)
                        conn.sendall(http_response)
            except (OSError, ssl.SSLError):
                pass

    thread = threading.Thread(target=_serve, daemon=True)
    thread.start()
    server = TlsServer(listener.getsockname()[1], ca_path, names, requests)
    try:
        yield server
    finally:
        stop.set()
        listener.close()
        thread.join(timeout=5)
