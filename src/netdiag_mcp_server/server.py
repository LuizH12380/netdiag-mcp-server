"""Adaptação do núcleo para ferramentas MCP (SDK oficial `mcp`, `MCPServer`)."""

from __future__ import annotations

import os
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from . import __version__
from .errors import NetdiagError
from .models import DnsLookupResult, HttpCheckResult, PingResult
from .policy import ALLOW_PRIVATE_ENV, allow_private_from_env
from .probes import NetDiag
from .validation import (
    DEFAULT_COUNT,
    DEFAULT_TIMEOUT_SECONDS,
    MAX_COUNT,
    MAX_TIMEOUT_SECONDS,
    MIN_COUNT,
    MIN_TIMEOUT_SECONDS,
)

_POLICY = (
    "Only public Internet destinations are allowed by default: targets that resolve to "
    "private, loopback, link-local or other non-public addresses are refused unless the "
    f"server operator sets {ALLOW_PRIVATE_ENV}=1."
)

INSTRUCTIONS = (
    "Safe, read-only network diagnostics. Use dns_lookup to check if a name resolves, "
    "ping to measure reachability, latency and packet loss of a host, and http_check to see "
    "the HTTP status and response time of a URL (redirects are reported, not followed). " + _POLICY
)

DNS_LOOKUP_DESCRIPTION = (
    "Resolve a hostname to its IPv4/IPv6 addresses using the server's DNS resolver. "
    "Use it to check whether a name exists and where it points; an IP address is returned "
    "unchanged. " + _POLICY
)
PING_DESCRIPTION = (
    "Send ICMP echo requests to a host and report packets sent/received, packet loss (%) "
    f"and round-trip latency min/avg/max in milliseconds. count is {MIN_COUNT}-{MAX_COUNT} "
    "(default 4) and each reply waits at most 2 seconds. 100% packet loss is a normal "
    "result (the host did not answer), not an error. " + _POLICY
)
HTTP_CHECK_DESCRIPTION = (
    "Make a single HTTP GET request to an http(s) URL and report the status code, reason "
    "phrase and response time in milliseconds; the body is not downloaded. Redirects are "
    "NOT followed: 3xx responses return redirect_location so you can decide whether to "
    "check it next. 4xx/5xx statuses are normal results. timeout_seconds is "
    f"{MIN_TIMEOUT_SECONDS}-{MAX_TIMEOUT_SECONDS} (default 5). " + _POLICY
)

_READ_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True
)

HostParam = Annotated[
    str,
    Field(
        description="Hostname (e.g. 'example.com') or IPv4/IPv6 address (e.g. '8.8.8.8'). "
        "No URLs, ports, paths or spaces.",
        max_length=253,
    ),
]


def build_server(netdiag: NetDiag) -> MCPServer:
    """Cria o servidor MCP usando o `NetDiag` recebido (real ou com dublês)."""
    mcp = MCPServer("netdiag", instructions=INSTRUCTIONS, version=__version__)

    def _call(fn, *args):
        try:
            return fn(*args)
        except NetdiagError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(title="DNS lookup", description=DNS_LOOKUP_DESCRIPTION, annotations=_READ_ONLY)
    def dns_lookup(host: HostParam) -> DnsLookupResult:
        return _call(netdiag.dns_lookup, host)

    @mcp.tool(title="Ping host", description=PING_DESCRIPTION, annotations=_READ_ONLY)
    def ping(
        host: HostParam,
        count: Annotated[
            int,
            Field(
                description=f"Number of ICMP echo requests to send ({MIN_COUNT}-{MAX_COUNT}).",
                ge=MIN_COUNT,
                le=MAX_COUNT,
            ),
        ] = DEFAULT_COUNT,
    ) -> PingResult:
        return _call(netdiag.ping, host, count)

    @mcp.tool(title="HTTP check", description=HTTP_CHECK_DESCRIPTION, annotations=_READ_ONLY)
    def http_check(
        url: Annotated[
            str,
            Field(
                description="Absolute http:// or https:// URL, e.g. 'https://example.com/'. "
                "Credentials in the URL are not allowed.",
                max_length=2048,
            ),
        ],
        timeout_seconds: Annotated[
            float,
            Field(
                description="Maximum time to wait for the response "
                f"({MIN_TIMEOUT_SECONDS}-{MAX_TIMEOUT_SECONDS} seconds).",
                ge=MIN_TIMEOUT_SECONDS,
                le=MAX_TIMEOUT_SECONDS,
            ),
        ] = DEFAULT_TIMEOUT_SECONDS,
    ) -> HttpCheckResult:
        return _call(netdiag.http_check, url, timeout_seconds)

    return mcp


def create_default_server() -> MCPServer:
    netdiag = NetDiag(allow_private=allow_private_from_env(os.environ))
    return build_server(netdiag)


def main() -> None:
    """Ponto de entrada do comando `netdiag-mcp` (transporte stdio)."""
    create_default_server().run("stdio")
