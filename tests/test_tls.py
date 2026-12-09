"""tls_certificate_info: decodificação pura, núcleo com dublês e adaptador contra TLS local."""

import datetime as dt
import socket
import ssl
import threading

import pytest

from netdiag_mcp_server.errors import (
    BlockedDestinationError,
    BlockedPortError,
    InvalidInputError,
    ProbeError,
)
from netdiag_mcp_server.policy import DEFAULT_TCP_PORTS
from netdiag_mcp_server.probes import NetDiag
from netdiag_mcp_server.tls import TlsHandshake, days_until, parse_certificate, tls_handshake

from .certs import make_certificate, tls_server
from .fakes import FakeResolver, FakeTlsFetcher

UTC = dt.UTC
NOW = dt.datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
TABLE = {
    "example.com": ["93.184.215.14", "2606:2800:21f:cb07:6820:80da:af6b:8b2c"],
    "intranet.example": ["10.0.0.5"],
}


def _cert(days_left: float = 30, **kwargs):
    return make_certificate(
        not_before=NOW - dt.timedelta(days=60),
        not_after=NOW + dt.timedelta(days=days_left),
        **kwargs,
    )


def make(fetcher=None, resolver=None, allow_private=False, tcp_ports=DEFAULT_TCP_PORTS):
    return NetDiag(
        resolver=resolver or FakeResolver(dict(TABLE)),
        tls_fetcher=fetcher or FakeTlsFetcher(TlsHandshake(_cert().der, "TLSv1.3", None)),
        wall_clock=lambda: NOW,
        allow_private=allow_private,
        tcp_ports=tcp_ports,
    )


class TestParseCertificate:
    def test_reads_subject_issuer_serial_validity_and_sans(self):
        details = parse_certificate(_cert(serial=0xABCDEF).der)
        assert details.subject == "CN=pinned.test"
        assert details.issuer == "CN=Netdiag Test CA,O=Netdiag Tests"
        assert details.serial_number == "ABCDEF"
        assert details.not_before == NOW - dt.timedelta(days=60)
        assert details.not_after == NOW + dt.timedelta(days=30)
        assert details.san_dns_names == ["pinned.test", "www.pinned.test"]
        assert details.san_ip_addresses == ["127.0.0.1"]

    def test_certificate_without_san(self):
        details = parse_certificate(_cert(dns_names=(), ip_addresses=()).der)
        assert (details.san_dns_names, details.san_ip_addresses) == ([], [])

    def test_garbage_is_value_error(self):
        with pytest.raises(ValueError):
            parse_certificate(b"not a certificate")

    @pytest.mark.parametrize(
        ("delta", "expected"),
        [
            (dt.timedelta(days=30), 30),
            (dt.timedelta(days=30, hours=23), 30),
            (dt.timedelta(hours=1), 0),
            (dt.timedelta(hours=-1), -1),
            (dt.timedelta(days=-3), -3),
        ],
    )
    def test_days_until(self, delta, expected):
        assert days_until(NOW + delta, NOW) == expected


class TestNetDiagTlsCertificateInfo:
    def test_valid_certificate(self):
        fetcher = FakeTlsFetcher(TlsHandshake(_cert(serial=0x10).der, "TLSv1.3", None))
        result = make(fetcher).tls_certificate_info("Example.com")
        assert result.model_dump() == {
            "host": "example.com",
            "address": "93.184.215.14",
            "port": 443,
            "subject": "CN=pinned.test",
            "issuer": "CN=Netdiag Test CA,O=Netdiag Tests",
            "serial_number": "10",
            "not_before": "2026-10-10T12:00:00Z",
            "not_after": "2027-01-08T12:00:00Z",
            "days_until_expiry": 30,
            "expired": False,
            "san_dns_names": ["pinned.test", "www.pinned.test"],
            "san_ip_addresses": ["127.0.0.1"],
            "tls_version": "TLSv1.3",
            "trusted": True,
            "verification_error": None,
        }
        assert fetcher.calls == [("example.com", "93.184.215.14", 443, 5.0)]

    def test_expired_certificate_is_a_result(self):
        reason = "certificate verify failed: certificate has expired"
        fetcher = FakeTlsFetcher(TlsHandshake(_cert(days_left=-3).der, "TLSv1.2", reason))
        result = make(fetcher).tls_certificate_info("example.com", 8443, 2)
        assert (result.expired, result.days_until_expiry) == (True, -3)
        assert (result.trusted, result.verification_error) == (False, reason)
        assert fetcher.calls == [("example.com", "93.184.215.14", 8443, 2.0)]

    def test_ip_literal_uses_ip_as_sni_target(self):
        resolver = FakeResolver({})
        fetcher = FakeTlsFetcher(TlsHandshake(_cert().der, "TLSv1.3", None))
        make(fetcher, resolver).tls_certificate_info("8.8.8.8")
        assert fetcher.calls[0][:2] == ("8.8.8.8", "8.8.8.8")
        assert resolver.calls == []

    def test_port_outside_allowlist_is_refused_before_resolution(self):
        resolver = FakeResolver(dict(TABLE))
        fetcher = FakeTlsFetcher(TlsHandshake(_cert().der, "TLSv1.3", None))
        with pytest.raises(BlockedPortError, match="NETDIAG_TCP_PORTS"):
            make(fetcher, resolver).tls_certificate_info("example.com", 3306)
        assert (resolver.calls, fetcher.calls) == ([], [])

    @pytest.mark.parametrize("host", ["169.254.169.254", "intranet.example", "::1"])
    def test_non_public_destination_is_blocked(self, host):
        fetcher = FakeTlsFetcher(TlsHandshake(_cert().der, "TLSv1.3", None))
        with pytest.raises(BlockedDestinationError, match="NETDIAG_ALLOW_PRIVATE"):
            make(fetcher).tls_certificate_info(host)
        assert fetcher.calls == []

    @pytest.mark.parametrize(
        ("host", "port", "timeout"),
        [("example.com; id", 443, 5), ("example.com", 0, 5), ("example.com", 443, 11)],
    )
    def test_invalid_input(self, host, port, timeout):
        fetcher = FakeTlsFetcher(TlsHandshake(_cert().der, "TLSv1.3", None))
        with pytest.raises(InvalidInputError):
            make(fetcher).tls_certificate_info(host, port, timeout)
        assert fetcher.calls == []

    def test_timeout_is_error(self):
        fetcher = FakeTlsFetcher(error=TimeoutError("timed out"))
        with pytest.raises(ProbeError, match=r"timed out after 5s"):
            make(fetcher).tls_certificate_info("example.com")

    def test_not_tls_is_error_with_hint(self):
        fetcher = FakeTlsFetcher(error=ssl.SSLError(1, "[SSL: WRONG_VERSION_NUMBER]"))
        with pytest.raises(ProbeError, match=r"TLS handshake .* failed.*tcp_check"):
            make(fetcher).tls_certificate_info("example.com")

    def test_refused_is_error_with_hint(self):
        fetcher = FakeTlsFetcher(error=ConnectionRefusedError(111, "Connection refused"))
        with pytest.raises(ProbeError, match=r"Connection refused.*tcp_check"):
            make(fetcher).tls_certificate_info("example.com")

    def test_undecodable_certificate_is_error(self):
        fetcher = FakeTlsFetcher(TlsHandshake(b"garbage", "TLSv1.3", None))
        with pytest.raises(ProbeError, match="could not be decoded"):
            make(fetcher).tls_certificate_info("example.com")


class TestTlsHandshakeAdapter:
    def test_trusted_certificate(self, tmp_path):
        certificate = make_certificate(dns_names=("pinned.test",), ip_addresses=())
        with tls_server(certificate, tmp_path) as server:
            context = ssl.create_default_context(cafile=str(server.ca_path))
            result = tls_handshake("pinned.test", "127.0.0.1", server.port, 3, context=context)
        assert result.der == certificate.der
        assert result.verification_error is None
        assert result.tls_version.startswith("TLSv1.")
        assert server.server_names == ["pinned.test"]

    def test_untrusted_certificate_is_still_read(self, tmp_path):
        certificate = make_certificate(dns_names=("pinned.test",), ip_addresses=())
        with tls_server(certificate, tmp_path) as server:
            # Contexto padrão do sistema: a CA de teste não é confiável.
            result = tls_handshake("pinned.test", "127.0.0.1", server.port, 3)
        assert result.der == certificate.der
        assert result.verification_error
        assert server.server_names == ["pinned.test", "pinned.test"]

    def test_hostname_mismatch_is_reported(self, tmp_path):
        certificate = make_certificate(dns_names=("other.test",), ip_addresses=())
        with tls_server(certificate, tmp_path) as server:
            context = ssl.create_default_context(cafile=str(server.ca_path))
            result = tls_handshake("pinned.test", "127.0.0.1", server.port, 3, context=context)
        assert result.der == certificate.der
        assert "pinned.test" in result.verification_error

    def test_plain_tcp_service_raises_ssl_error(self):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            port = listener.getsockname()[1]

            def _accept_and_reply():
                conn, _ = listener.accept()
                with conn:
                    conn.sendall(b"SSH-2.0-OpenSSH_9.9\r\n" * 20)

            thread = threading.Thread(target=_accept_and_reply, daemon=True)
            thread.start()
            with pytest.raises((ssl.SSLError, ConnectionError)):
                tls_handshake("pinned.test", "127.0.0.1", port, 3)
            thread.join(timeout=5)

    def test_refused(self):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            port = listener.getsockname()[1]
        with pytest.raises(ConnectionRefusedError):
            tls_handshake("pinned.test", "127.0.0.1", port, 2)
