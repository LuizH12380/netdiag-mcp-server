"""Teste de fumaça: sobe o servidor real via stdio (subprocesso) e conversa com ele.

Usa apenas endereços IP literais, então não há resolução DNS nem tráfego de rede.
"""

import json
import socket
import subprocess
import sys

import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.shared.exceptions import MCPError

from .certs import make_certificate, tls_server

pytestmark = pytest.mark.anyio


def _params(env: dict[str, str] | None = None) -> StdioServerParameters:
    return StdioServerParameters(command=sys.executable, args=["-m", "netdiag_mcp_server"], env=env)


async def test_stdio_lists_tools_and_blocks_loopback_by_default():
    async with Client(_params()) as client:
        names = sorted(tool.name for tool in (await client.list_tools()).tools)
        assert names == ["dns_lookup", "http_check", "ping", "tcp_check", "tls_certificate_info"]
        result = await client.call_tool("dns_lookup", {"host": "127.0.0.1"})
        assert result.is_error is True
        assert "NETDIAG_ALLOW_PRIVATE" in result.content[0].text


async def test_stdio_respects_allow_private_env():
    async with Client(_params({"NETDIAG_ALLOW_PRIVATE": "1"})) as client:
        result = await client.call_tool("dns_lookup", {"host": "127.0.0.1"})
        assert result.is_error is False
        assert result.structured_content == {"host": "127.0.0.1", "addresses": ["127.0.0.1"]}


async def test_stdio_tcp_check_against_local_listener_with_custom_allowlist():
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
        env = {"NETDIAG_ALLOW_PRIVATE": "1", "NETDIAG_TCP_PORTS": f"22,{port}"}
        async with Client(_params(env)) as client:
            policy = await client.read_resource("netdiag://policy")
            assert json.loads(policy.contents[0].text) == {
                "allow_private": True,
                "tcp_ports": f"22,{port}",
            }
            result = await client.call_tool("tcp_check", {"host": "127.0.0.1", "port": port})
            assert result.is_error is False
            assert result.structured_content["status"] == "open"


async def test_stdio_tls_certificate_info_against_local_tls_server(tmp_path):
    certificate = make_certificate(dns_names=("localhost",), ip_addresses=("127.0.0.1",))
    with tls_server(certificate, tmp_path) as server:
        env = {"NETDIAG_ALLOW_PRIVATE": "1", "NETDIAG_TCP_PORTS": f"443,{server.port}"}
        async with Client(_params(env)) as client:
            result = await client.call_tool(
                "tls_certificate_info", {"host": "127.0.0.1", "port": server.port}
            )
    assert result.is_error is False
    content = result.structured_content
    assert content["address"] == "127.0.0.1"
    assert content["san_ip_addresses"] == ["127.0.0.1"]
    assert content["issuer"] == "CN=Netdiag Test CA,O=Netdiag Tests"
    assert content["trusted"] is False  # CA de teste fora do repositório do sistema
    assert content["verification_error"]
    assert 29 <= content["days_until_expiry"] <= 30


async def test_stdio_http_check_refuses_port_outside_allowlist():
    async with Client(_params({"NETDIAG_ALLOW_PRIVATE": "1"})) as client:
        result = await client.call_tool("http_check", {"url": "http://127.0.0.1:6379/"})
    assert result.is_error is True
    assert "NETDIAG_TCP_PORTS" in result.content[0].text


async def test_stdio_invalid_port_allowlist_prevents_startup():
    with pytest.raises((MCPError, OSError, ExceptionGroup)):
        async with Client(_params({"NETDIAG_TCP_PORTS": "80,abc"})) as client:
            await client.list_tools()


def test_invalid_port_allowlist_exits_with_clear_message():
    completed = subprocess.run(
        [sys.executable, "-m", "netdiag_mcp_server"],
        env={"NETDIAG_TCP_PORTS": "80,abc"},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert completed.returncode == 1
    assert "NETDIAG_TCP_PORTS" in completed.stderr
    assert "'abc'" in completed.stderr
    assert "Traceback" not in completed.stderr
