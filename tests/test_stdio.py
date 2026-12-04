"""Teste de fumaça: sobe o servidor real via stdio (subprocesso) e conversa com ele.

Usa apenas endereços IP literais, então não há resolução DNS nem tráfego de rede.
"""

import sys

import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters

pytestmark = pytest.mark.anyio


def _params(env: dict[str, str] | None = None) -> StdioServerParameters:
    return StdioServerParameters(command=sys.executable, args=["-m", "netdiag_mcp_server"], env=env)


async def test_stdio_lists_tools_and_blocks_loopback_by_default():
    async with Client(_params()) as client:
        names = sorted(tool.name for tool in (await client.list_tools()).tools)
        assert names == ["dns_lookup", "http_check", "ping"]
        result = await client.call_tool("dns_lookup", {"host": "127.0.0.1"})
        assert result.is_error is True
        assert "NETDIAG_ALLOW_PRIVATE" in result.content[0].text


async def test_stdio_respects_allow_private_env():
    async with Client(_params({"NETDIAG_ALLOW_PRIVATE": "1"})) as client:
        result = await client.call_tool("dns_lookup", {"host": "127.0.0.1"})
        assert result.is_error is False
        assert result.structured_content == {"host": "127.0.0.1", "addresses": ["127.0.0.1"]}
