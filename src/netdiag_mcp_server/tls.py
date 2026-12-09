"""Leitura do certificado TLS: adaptador de handshake e decodificação pura do DER.

O handshake sempre conecta ao IP já validado e usa o nome pedido como SNI. Um
certificado inválido (vencido, autoassinado, para outro nome) ainda é lido: o motivo
da recusa vira dado do resultado, não falha (ver ADR 0003).
"""

from __future__ import annotations

import datetime as dt
import math
import socket
import ssl
from typing import NamedTuple

from cryptography import x509


class TlsHandshake(NamedTuple):
    der: bytes
    tls_version: str
    verification_error: str | None


class CertificateDetails(NamedTuple):
    subject: str
    issuer: str
    serial_number: str
    not_before: dt.datetime
    not_after: dt.datetime
    san_dns_names: list[str]
    san_ip_addresses: list[str]


def _handshake(
    host: str, address: str, port: int, timeout: float, context: ssl.SSLContext
) -> tuple[bytes, str]:
    with (
        socket.create_connection((address, port), timeout) as raw,
        context.wrap_socket(raw, server_hostname=host) as tls,
    ):
        der = tls.getpeercert(binary_form=True)
        if not der:
            raise ssl.SSLError("the server did not present a certificate")
        return der, tls.version() or "unknown"


def tls_handshake(
    host: str,
    address: str,
    port: int,
    timeout: float,
    *,
    context: ssl.SSLContext | None = None,
) -> TlsHandshake:
    """Handshake com verificação; se o certificado for recusado, repete sem verificação
    só para lê-lo e devolve o motivo em `verification_error`. Nada é enviado depois."""
    verifying = context or ssl.create_default_context()
    try:
        der, version = _handshake(host, address, port, timeout, verifying)
        return TlsHandshake(der, version, None)
    except ssl.SSLCertVerificationError as exc:
        reason = exc.verify_message or getattr(exc, "reason", None) or str(exc)
    reading = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    reading.check_hostname = False
    reading.verify_mode = ssl.CERT_NONE
    der, version = _handshake(host, address, port, timeout, reading)
    return TlsHandshake(der, version, str(reason))


def parse_certificate(der: bytes) -> CertificateDetails:
    """Decodifica um certificado X.509 em DER. Levanta ValueError se for inválido."""
    cert = x509.load_der_x509_certificate(der)
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        dns_names = san.get_values_for_type(x509.DNSName)
        ip_addresses = [str(ip) for ip in san.get_values_for_type(x509.IPAddress)]
    except x509.ExtensionNotFound:
        dns_names, ip_addresses = [], []
    return CertificateDetails(
        subject=cert.subject.rfc4514_string(),
        issuer=cert.issuer.rfc4514_string(),
        serial_number=f"{cert.serial_number:X}",
        not_before=cert.not_valid_before_utc,
        not_after=cert.not_valid_after_utc,
        san_dns_names=list(dns_names),
        san_ip_addresses=ip_addresses,
    )


def days_until(moment: dt.datetime, now: dt.datetime) -> int:
    """Dias inteiros até `moment` (arredonda para baixo; negativo se já passou)."""
    return math.floor((moment - now).total_seconds() / 86400)


def iso_utc(moment: dt.datetime) -> str:
    return moment.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
