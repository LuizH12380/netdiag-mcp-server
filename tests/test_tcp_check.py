"""Sonda tcp_check com conector e relógio injetados (sem rede)."""

import pytest

from netdiag_mcp_server.errors import (
    BlockedDestinationError,
    BlockedPortError,
    InvalidInputError,
    ResolutionError,
)
from netdiag_mcp_server.policy import DEFAULT_TCP_PORTS
from netdiag_mcp_server.probes import NetDiag

from .fakes import FakeClock, FakeConnector, FakeResolver

TABLE = {
    "example.com": ["93.184.215.14", "2606:2800:21f:cb07:6820:80da:af6b:8b2c"],
    "dns.google": ["8.8.8.8", "8.8.4.4"],
    "intranet.example": ["10.0.0.5"],
}


def make(connector=None, resolver=None, allow_private=False, tcp_ports=DEFAULT_TCP_PORTS):
    return NetDiag(
        resolver=resolver or FakeResolver(dict(TABLE)),
        connector=connector or FakeConnector(),
        clock=FakeClock(step=0.03),
        allow_private=allow_private,
        tcp_ports=tcp_ports,
    )


def test_open_port_reports_elapsed_and_probed_address():
    connector = FakeConnector()
    result = make(connector).tcp_check("Example.com", 443)
    assert result.model_dump() == {
        "host": "example.com",
        "address": "93.184.215.14",
        "port": 443,
        "status": "open",
        "elapsed_ms": 30.0,
        "detail": None,
    }
    assert connector.calls == [("93.184.215.14", 443, 5.0)]


def test_connects_to_validated_ip_not_to_name():
    connector = FakeConnector()
    make(connector).tcp_check("dns.google", 53, timeout_seconds=2)
    assert connector.calls == [("8.8.8.8", 53, 2.0)]


def test_refused_is_a_result():
    result = make(FakeConnector(error=ConnectionRefusedError(111, "Connection refused"))).tcp_check(
        "8.8.8.8", 443
    )
    assert result.status == "refused"
    assert result.elapsed_ms is None
    assert result.detail == "Connection refused"


def test_timeout_is_a_result():
    result = make(FakeConnector(error=TimeoutError("timed out"))).tcp_check(
        "8.8.8.8", 443, timeout_seconds=3
    )
    assert result.status == "timeout"
    assert result.elapsed_ms is None
    assert "3s" in result.detail


def test_other_os_error_is_unreachable():
    result = make(FakeConnector(error=OSError(101, "Network is unreachable"))).tcp_check(
        "2001:4860:4860::8888", 443
    )
    assert result.status == "unreachable"
    assert result.detail == "Network is unreachable"


def test_port_outside_allowlist_checked_before_resolution():
    resolver = FakeResolver(dict(TABLE))
    connector = FakeConnector()
    with pytest.raises(BlockedPortError):
        make(connector, resolver).tcp_check("example.com", 3306)
    assert resolver.calls == []
    assert connector.calls == []


def test_custom_allowlist():
    connector = FakeConnector()
    make(connector, tcp_ports=frozenset({3306})).tcp_check("8.8.8.8", 3306)
    assert connector.calls[0][1] == 3306


def test_internal_destination_blocked():
    connector = FakeConnector()
    with pytest.raises(BlockedDestinationError, match="NETDIAG_ALLOW_PRIVATE"):
        make(connector).tcp_check("169.254.169.254", 80)
    with pytest.raises(BlockedDestinationError):
        make(connector).tcp_check("intranet.example", 22)
    assert connector.calls == []


def test_allow_private_permits_lan():
    connector = FakeConnector()
    result = make(connector, allow_private=True).tcp_check("192.168.1.1", 22)
    assert result.status == "open"


@pytest.mark.parametrize(
    ("host", "port", "timeout"),
    [
        ("example.com:443", 443, 5),
        ("example.com; nc -l 4444", 443, 5),
        ("example.com", 0, 5),
        ("example.com", 70000, 5),
        ("example.com", 443, 0),
        ("example.com", 443, 11),
    ],
)
def test_invalid_input_never_connects(host, port, timeout):
    connector = FakeConnector()
    with pytest.raises(InvalidInputError):
        make(connector).tcp_check(host, port, timeout_seconds=timeout)
    assert connector.calls == []


def test_unknown_name():
    with pytest.raises(ResolutionError):
        make().tcp_check("nope.example", 443)
