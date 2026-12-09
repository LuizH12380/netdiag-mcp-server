"""Adaptação do núcleo para ferramentas MCP (SDK oficial `mcp`, `MCPServer`)."""

from __future__ import annotations

import json
import os
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.shared.exceptions import MCPError
from mcp.types import INVALID_PARAMS, ToolAnnotations
from pydantic import Field

from . import __version__, guide
from .errors import NetdiagError
from .models import (
    DnsLookupResult,
    HttpCheckResult,
    PingResult,
    TcpCheckResult,
    TlsCertificateResult,
)
from .policy import (
    ALLOW_PRIVATE_ENV,
    TCP_PORTS_ENV,
    allow_private_from_env,
    describe_ports,
    tcp_ports_from_env,
)
from .probes import DEFAULT_TLS_PORT, NetDiag
from .validation import (
    DEFAULT_COUNT,
    DEFAULT_TIMEOUT_SECONDS,
    MAX_COUNT,
    MAX_PORT,
    MAX_TIMEOUT_SECONDS,
    MIN_COUNT,
    MIN_PORT,
    MIN_TIMEOUT_SECONDS,
)

_POLICY = (
    "Only public Internet destinations are allowed by default: targets that resolve to "
    "private, loopback, link-local or other non-public addresses are refused unless the "
    f"server operator sets {ALLOW_PRIVATE_ENV}=1."
)

INSTRUCTIONS = (
    "Safe, read-only network diagnostics. Use dns_lookup to check if a name resolves, "
    "ping to measure reachability, latency and packet loss of a host, tcp_check to see if "
    "a TCP port accepts connections, and http_check to see the HTTP status and response "
    "time of a URL (redirects are reported, not followed), and tls_certificate_info to read "
    "the TLS certificate of a host (issuer, expiry, SANs, trusted or not). For a full "
    "diagnosis, run them in this order: dns_lookup -> ping -> tcp_check -> http_check -> "
    f"tls_certificate_info for HTTPS (see the "
    f"'{guide.PROMPT_NAME}' prompt and the {guide.GUIDE_URI} resource). " + _POLICY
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


def http_check_description(tcp_ports: frozenset[int]) -> str:
    return (
        "Make a single HTTP GET request to an http(s) URL and report the contacted IP "
        "address, status code, reason phrase and response time in milliseconds; the body is "
        "not downloaded. The connection goes to the IP approved by the policy (no second DNS "
        "lookup), while the Host header, TLS SNI and certificate check keep the URL host. "
        "Redirects are NOT followed: 3xx responses return redirect_location so you can decide "
        "whether to check it next. 4xx/5xx statuses are normal results. The URL port (or "
        "80/443 by scheme) must be one of: "
        f"{describe_ports(tcp_ports)} (configured by the operator with {TCP_PORTS_ENV}). "
        f"timeout_seconds is {MIN_TIMEOUT_SECONDS}-{MAX_TIMEOUT_SECONDS} (default 5). " + _POLICY
    )


def tcp_check_description(tcp_ports: frozenset[int]) -> str:
    return (
        "Try a single TCP handshake to host:port and report status: open (connection "
        "accepted, with elapsed_ms), refused (host up, nothing listening), timeout (no "
        "answer: filtered by a firewall or host down) or unreachable. Nothing is sent after "
        "the handshake. Use it when ping shows 100% loss (ICMP is often blocked) or to check "
        "non-HTTP services. Only these TCP ports are allowed by this server: "
        f"{describe_ports(tcp_ports)} (configured by the operator with {TCP_PORTS_ENV}). "
        f"timeout_seconds is {MIN_TIMEOUT_SECONDS}-{MAX_TIMEOUT_SECONDS} (default 5). " + _POLICY
    )


def tls_certificate_info_description(tcp_ports: frozenset[int]) -> str:
    return (
        "Do a TLS handshake with host:port (default 443), using host as SNI, and report the "
        "server certificate: subject, issuer, serial_number, not_before/not_after (UTC), "
        "days_until_expiry (negative when expired), expired, SAN DNS names and IPs, the TLS "
        "version, and trusted (valid chain and name for the server's system CA store) with "
        "verification_error when it is not. Expired, self-signed or wrong-name certificates "
        "are normal results, not errors. Nothing is sent after the handshake. Only these "
        f"ports are allowed: {describe_ports(tcp_ports)} (configured by the operator with "
        f"{TCP_PORTS_ENV}). timeout_seconds is {MIN_TIMEOUT_SECONDS}-{MAX_TIMEOUT_SECONDS} "
        "(default 5). " + _POLICY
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

    @mcp.tool(
        title="TCP port check",
        description=tcp_check_description(netdiag.tcp_ports),
        annotations=_READ_ONLY,
    )
    def tcp_check(
        host: HostParam,
        port: Annotated[
            int,
            Field(
                description="TCP port to check, e.g. 443. Must be in the server allowlist.",
                ge=MIN_PORT,
                le=MAX_PORT,
            ),
        ],
        timeout_seconds: Annotated[
            float,
            Field(
                description="Maximum time to wait for the handshake "
                f"({MIN_TIMEOUT_SECONDS}-{MAX_TIMEOUT_SECONDS} seconds).",
                ge=MIN_TIMEOUT_SECONDS,
                le=MAX_TIMEOUT_SECONDS,
            ),
        ] = DEFAULT_TIMEOUT_SECONDS,
    ) -> TcpCheckResult:
        return _call(netdiag.tcp_check, host, port, timeout_seconds)

    @mcp.tool(
        title="HTTP check",
        description=http_check_description(netdiag.tcp_ports),
        annotations=_READ_ONLY,
    )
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

    @mcp.tool(
        title="TLS certificate info",
        description=tls_certificate_info_description(netdiag.tcp_ports),
        annotations=_READ_ONLY,
    )
    def tls_certificate_info(
        host: HostParam,
        port: Annotated[
            int,
            Field(
                description="TCP port of the TLS service, e.g. 443 or 8443. Must be in the "
                "server allowlist.",
                ge=MIN_PORT,
                le=MAX_PORT,
            ),
        ] = DEFAULT_TLS_PORT,
        timeout_seconds: Annotated[
            float,
            Field(
                description="Maximum time to wait for the TLS handshake "
                f"({MIN_TIMEOUT_SECONDS}-{MAX_TIMEOUT_SECONDS} seconds).",
                ge=MIN_TIMEOUT_SECONDS,
                le=MAX_TIMEOUT_SECONDS,
            ),
        ] = DEFAULT_TIMEOUT_SECONDS,
    ) -> TlsCertificateResult:
        return _call(netdiag.tls_certificate_info, host, port, timeout_seconds)

    @mcp.prompt(
        name=guide.PROMPT_NAME,
        title="Guided network diagnosis",
        description=guide.PROMPT_DESCRIPTION,
    )
    def guided_diagnosis(
        target: Annotated[str, Field(description=guide.TARGET_DESCRIPTION)],
    ) -> str:
        try:
            return guide.render_prompt(target)
        except NetdiagError as exc:
            raise MCPError(INVALID_PARAMS, str(exc)) from exc

    @mcp.resource(
        guide.GUIDE_URI,
        name="diagnosis_guide",
        title="Guided network diagnosis playbook",
        description="Order of tool calls (dns -> ping -> tcp -> http), stop conditions and "
        "how to interpret combined results.",
        mime_type="text/markdown",
    )
    def diagnosis_guide() -> str:
        return guide.GUIDE_MARKDOWN

    @mcp.resource(
        guide.POLICY_URI,
        name="policy",
        title="Effective netdiag policy",
        description="Whether non-public destinations are allowed and which TCP ports "
        "tcp_check, http_check and tls_certificate_info may use on this server.",
        mime_type="application/json",
    )
    def policy() -> str:
        document = guide.policy_document(
            allow_private=netdiag.allow_private, tcp_ports=netdiag.tcp_ports
        )
        return json.dumps(document)

    return mcp


def create_default_server() -> MCPServer:
    netdiag = NetDiag(
        allow_private=allow_private_from_env(os.environ),
        tcp_ports=tcp_ports_from_env(os.environ),
    )
    return build_server(netdiag)


def main() -> None:
    """Ponto de entrada do comando `netdiag-mcp` (transporte stdio)."""
    try:
        server = create_default_server()
    except ValueError as exc:  # configuração inválida: falha segura, sem traceback
        raise SystemExit(f"netdiag-mcp: {exc}") from None
    server.run("stdio")
