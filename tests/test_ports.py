"""Allowlist de portas TCP (NETDIAG_TCP_PORTS) e validação de porta."""

import pytest

from netdiag_mcp_server.errors import BlockedPortError, InvalidInputError
from netdiag_mcp_server.policy import (
    DEFAULT_TCP_PORTS,
    TCP_PORTS_ENV,
    describe_ports,
    ensure_port_allowed,
    parse_port_allowlist,
    tcp_ports_from_env,
)
from netdiag_mcp_server.validation import validate_port


def test_default_allowlist_is_small_and_common():
    assert sorted(DEFAULT_TCP_PORTS) == [
        22,
        25,
        53,
        80,
        110,
        143,
        443,
        465,
        587,
        993,
        995,
        8080,
        8443,
    ]


@pytest.mark.parametrize("value", [None, "", "   "])
def test_unset_or_empty_uses_default(value):
    assert parse_port_allowlist(value) == DEFAULT_TCP_PORTS


def test_list_and_ranges_with_spaces():
    assert parse_port_allowlist(" 443, 8000-8003 ,22") == frozenset(
        {22, 443, 8000, 8001, 8002, 8003}
    )


def test_full_range_must_be_explicit():
    assert len(parse_port_allowlist("1-65535")) == 65535


@pytest.mark.parametrize(
    ("value", "fragment"),
    [
        ("80,abc", "'abc'"),
        ("0", "'0'"),
        ("65536", "'65536'"),
        ("90-80", "'90-80'"),
        ("80,,443", "''"),
        ("*", "'*'"),
        ("-1", "'-1'"),
        ("1-2-3", "'1-2-3'"),
    ],
)
def test_malformed_values_raise_with_the_offending_item(value, fragment):
    with pytest.raises(ValueError, match=TCP_PORTS_ENV) as info:
        parse_port_allowlist(value)
    assert fragment in str(info.value)


def test_from_env():
    assert tcp_ports_from_env({TCP_PORTS_ENV: "22,443"}) == frozenset({22, 443})
    assert tcp_ports_from_env({}) == DEFAULT_TCP_PORTS


def test_describe_ports_compacts_ranges():
    assert describe_ports(frozenset({443, 22, 8000, 8001, 8002, 80})) == "22,80,443,8000-8002"


def test_port_outside_allowlist_is_blocked_with_hint():
    with pytest.raises(BlockedPortError) as info:
        ensure_port_allowed(3306, frozenset({22, 443}))
    message = str(info.value)
    assert "3306" in message
    assert "22,443" in message
    assert TCP_PORTS_ENV in message


def test_port_in_allowlist_passes():
    ensure_port_allowed(443, frozenset({22, 443}))


@pytest.mark.parametrize("port", [1, 443, 65535])
def test_validate_port_ok(port):
    assert validate_port(port) == port


@pytest.mark.parametrize("port", [0, -1, 65536, "443", 443.0, True, None])
def test_validate_port_rejects(port):
    with pytest.raises(InvalidInputError, match="between 1 and 65535"):
        validate_port(port)
