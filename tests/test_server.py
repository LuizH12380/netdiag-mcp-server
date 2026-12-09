"""Servidor MCP de ponta a ponta com o cliente oficial do SDK (in-memory) e dublês."""

import datetime as dt

import pytest
from mcp import Client

from netdiag_mcp_server.probes import CommandResult, HttpResponse, NetDiag
from netdiag_mcp_server.server import build_server
from netdiag_mcp_server.tls import TlsHandshake

from .certs import make_certificate
from .fakes import (
    IPUTILS_OK,
    FakeClock,
    FakeConnector,
    FakeFetcher,
    FakeResolver,
    FakeRunner,
    FakeTlsFetcher,
)

NOW = dt.datetime(2026, 12, 9, 12, 0, tzinfo=dt.UTC)

pytestmark = pytest.mark.anyio


@pytest.fixture
def runner():
    return FakeRunner(CommandResult(0, IPUTILS_OK, ""))


@pytest.fixture
def fetcher():
    return FakeFetcher(HttpResponse(301, "Moved Permanently", "https://www.example.com/"))


@pytest.fixture
def connector():
    return FakeConnector()


@pytest.fixture
def tls_fetcher():
    cert = make_certificate(
        not_before=NOW - dt.timedelta(days=60), not_after=NOW + dt.timedelta(days=12)
    )
    return FakeTlsFetcher(TlsHandshake(cert.der, "TLSv1.3", None))


@pytest.fixture
async def client(runner, fetcher, connector, tls_fetcher):
    netdiag = NetDiag(
        resolver=FakeResolver(
            {
                "dns.google": ["8.8.8.8", "8.8.4.4"],
                "example.com": ["93.184.215.14"],
                "lan.example": ["10.1.1.1"],
            }
        ),
        runner=runner,
        fetcher=fetcher,
        connector=connector,
        clock=FakeClock(step=0.25),
        tls_fetcher=tls_fetcher,
        wall_clock=lambda: NOW,
    )
    async with Client(build_server(netdiag)) as c:
        yield c


def _text(result) -> str:
    return " ".join(getattr(block, "text", "") for block in result.content)


async def test_lists_five_well_described_read_only_tools(client):
    tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    assert set(tools) == {"dns_lookup", "ping", "tcp_check", "http_check", "tls_certificate_info"}
    for tool in tools.values():
        assert tool.description and len(tool.description) > 80
        assert "NETDIAG_ALLOW_PRIVATE" in tool.description
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False
        assert tool.annotations.open_world_hint is True
        assert tool.output_schema is not None
        for prop in tool.input_schema["properties"].values():
            assert prop.get("description")


async def test_input_schemas_publish_limits(client):
    tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    count = tools["ping"].input_schema["properties"]["count"]
    assert (count["minimum"], count["maximum"], count["default"]) == (1, 10, 4)
    timeout = tools["http_check"].input_schema["properties"]["timeout_seconds"]
    assert (timeout["minimum"], timeout["maximum"], timeout["default"]) == (1, 10, 5)
    assert tools["ping"].input_schema["required"] == ["host"]
    assert tools["http_check"].input_schema["required"] == ["url"]
    assert tools["dns_lookup"].input_schema["required"] == ["host"]
    assert "NETDIAG_TCP_PORTS" in tools["http_check"].description


async def test_dns_lookup(client):
    result = await client.call_tool("dns_lookup", {"host": "dns.google"})
    assert result.is_error is False
    assert result.structured_content == {"host": "dns.google", "addresses": ["8.8.8.8", "8.8.4.4"]}


async def test_ping(client, runner):
    result = await client.call_tool("ping", {"host": "dns.google", "count": 3})
    assert result.is_error is False
    assert result.structured_content["packet_loss_percent"] == 0.0
    assert result.structured_content["rtt_avg_ms"] == 12.5
    assert runner.calls[0][0] == ["ping", "-n", "-c", "3", "-W", "2", "8.8.8.8"]


async def test_http_check_reports_redirect(client, fetcher):
    result = await client.call_tool("http_check", {"url": "https://example.com/"})
    assert result.is_error is False
    assert result.structured_content == {
        "url": "https://example.com/",
        "address": "93.184.215.14",
        "status_code": 301,
        "reason": "Moved Permanently",
        "elapsed_ms": 250.0,
        "redirect_location": "https://www.example.com/",
    }
    assert fetcher.calls == [("https://example.com/", "93.184.215.14", 5.0)]


async def test_http_check_port_outside_allowlist_is_actionable(client, fetcher):
    result = await client.call_tool("http_check", {"url": "http://example.com:6379/"})
    assert result.is_error is True
    assert "NETDIAG_TCP_PORTS" in _text(result)
    assert fetcher.calls == []


async def test_injection_attempt_is_tool_error_and_runs_nothing(client, runner):
    result = await client.call_tool("ping", {"host": "example.com; rm -rf ~"})
    assert result.is_error is True
    assert "Invalid host" in _text(result)
    assert "example.com" in _text(result)
    assert runner.calls == []


async def test_count_above_limit_is_rejected(client, runner):
    result = await client.call_tool("ping", {"host": "dns.google", "count": 1000})
    assert result.is_error is True
    assert runner.calls == []


async def test_private_destination_is_blocked_with_hint(client, fetcher):
    result = await client.call_tool("http_check", {"url": "http://127.0.0.1:8080/"})
    assert result.is_error is True
    assert "127.0.0.1" in _text(result)
    assert "NETDIAG_ALLOW_PRIVATE" in _text(result)
    assert fetcher.calls == []


async def test_name_resolving_to_lan_is_blocked(client, runner):
    result = await client.call_tool("ping", {"host": "lan.example"})
    assert result.is_error is True
    assert "10.1.1.1" in _text(result)
    assert runner.calls == []


async def test_bad_scheme_is_actionable(client):
    result = await client.call_tool("http_check", {"url": "file:///etc/passwd"})
    assert result.is_error is True
    assert "https://example.com/" in _text(result)


async def test_unknown_host_is_actionable(client):
    result = await client.call_tool("dns_lookup", {"host": "nope.example"})
    assert result.is_error is True
    assert "Could not resolve host" in _text(result)


async def test_tcp_check_schema_publishes_limits_and_allowlist(client):
    tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    tool = tools["tcp_check"]
    assert tool.input_schema["required"] == ["host", "port"]
    port = tool.input_schema["properties"]["port"]
    assert (port["minimum"], port["maximum"]) == (1, 65535)
    timeout = tool.input_schema["properties"]["timeout_seconds"]
    assert (timeout["minimum"], timeout["maximum"], timeout["default"]) == (1, 10, 5)
    assert "NETDIAG_TCP_PORTS" in tool.description
    assert "443" in tool.description


async def test_tcp_check_open(client, connector):
    result = await client.call_tool("tcp_check", {"host": "example.com", "port": 443})
    assert result.is_error is False
    assert result.structured_content == {
        "host": "example.com",
        "address": "93.184.215.14",
        "port": 443,
        "status": "open",
        "elapsed_ms": 250.0,
        "detail": None,
    }
    assert connector.calls == [("93.184.215.14", 443, 5.0)]


async def test_tcp_check_refused_is_not_an_error(client, connector):
    connector.error = ConnectionRefusedError(111, "Connection refused")
    result = await client.call_tool("tcp_check", {"host": "8.8.8.8", "port": 22})
    assert result.is_error is False
    assert result.structured_content["status"] == "refused"


async def test_tcp_check_port_outside_allowlist_is_actionable(client, connector):
    result = await client.call_tool("tcp_check", {"host": "example.com", "port": 3306})
    assert result.is_error is True
    assert "NETDIAG_TCP_PORTS" in _text(result)
    assert "443" in _text(result)
    assert connector.calls == []


async def test_tcp_check_blocks_metadata_endpoint(client, connector):
    result = await client.call_tool("tcp_check", {"host": "169.254.169.254", "port": 80})
    assert result.is_error is True
    assert "NETDIAG_ALLOW_PRIVATE" in _text(result)
    assert connector.calls == []


async def test_tls_certificate_info_schema(client):
    tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    tool = tools["tls_certificate_info"]
    assert tool.input_schema["required"] == ["host"]
    port = tool.input_schema["properties"]["port"]
    assert (port["minimum"], port["maximum"], port["default"]) == (1, 65535, 443)
    timeout = tool.input_schema["properties"]["timeout_seconds"]
    assert (timeout["minimum"], timeout["maximum"], timeout["default"]) == (1, 10, 5)
    assert "NETDIAG_TCP_PORTS" in tool.description
    assert "days_until_expiry" in tool.description
    assert set(tool.output_schema["properties"]) >= {"issuer", "not_after", "san_dns_names"}


async def test_tls_certificate_info(client, tls_fetcher):
    result = await client.call_tool("tls_certificate_info", {"host": "example.com"})
    assert result.is_error is False
    content = result.structured_content
    assert content["address"] == "93.184.215.14"
    assert content["issuer"] == "CN=Netdiag Test CA,O=Netdiag Tests"
    assert (content["days_until_expiry"], content["expired"], content["trusted"]) == (
        12,
        False,
        True,
    )
    assert content["san_dns_names"] == ["pinned.test", "www.pinned.test"]
    assert tls_fetcher.calls == [("example.com", "93.184.215.14", 443, 5.0)]


async def test_tls_certificate_info_blocks_private_and_disallowed_port(client, tls_fetcher):
    blocked = await client.call_tool("tls_certificate_info", {"host": "lan.example"})
    assert blocked.is_error is True
    assert "NETDIAG_ALLOW_PRIVATE" in _text(blocked)
    port = await client.call_tool("tls_certificate_info", {"host": "example.com", "port": 3306})
    assert port.is_error is True
    assert "NETDIAG_TCP_PORTS" in _text(port)
    assert tls_fetcher.calls == []


async def test_tls_certificate_info_handshake_failure_is_actionable(client, tls_fetcher):
    tls_fetcher.error = ConnectionRefusedError(111, "Connection refused")
    result = await client.call_tool("tls_certificate_info", {"host": "example.com"})
    assert result.is_error is True
    assert "tcp_check" in _text(result)
