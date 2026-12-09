"""Roteiro de diagnóstico guiado (dns -> ping -> tcp -> http -> tls), sem o SDK MCP.

O texto é para o agente, por isso fica em inglês. O alvo do prompt é validado com as
mesmas regras das ferramentas antes de entrar no texto, então o argumento não consegue
injetar instruções arbitrárias.
"""

from __future__ import annotations

from typing import NamedTuple

from .policy import describe_ports
from .validation import validate_host, validate_url

PROMPT_NAME = "guided_diagnosis"
GUIDE_URI = "netdiag://guides/diagnosis"
POLICY_URI = "netdiag://policy"

PROMPT_DESCRIPTION = (
    "Step-by-step network diagnosis of a host or URL: dns_lookup -> ping -> tcp_check -> "
    "http_check -> tls_certificate_info (HTTPS), with stop conditions and how to interpret "
    "combined results."
)
TARGET_DESCRIPTION = (
    "Hostname (e.g. 'example.com'), IP address (e.g. '1.1.1.1') or http(s) URL "
    "(e.g. 'https://example.com/status') to diagnose."
)


class Target(NamedTuple):
    subject: str
    host: str
    ports: tuple[int, ...]
    url: str
    tls_port: int | None


def parse_target(target: str) -> Target:
    """Valida o alvo e escolhe portas/URL sugeridas. Levanta InvalidInputError."""
    if isinstance(target, str) and "://" in target:
        url = validate_url(target)
        default_port = 443 if url.scheme == "https" else 80
        port = url.port or default_port
        tls_port = port if url.scheme == "https" else None
        return Target(url.url, url.host, (port,), url.url, tls_port)
    host = validate_host(target)
    url_host = f"[{host}]" if ":" in host else host
    return Target(host, host, (443, 80), f"https://{url_host}/", 443)


_INTERPRETATION = """\
How to read combined results:
- DNS fails -> DNS problem (typo, missing record or resolver issue); nothing else will work.
- ping 100% loss + TCP open -> ICMP is filtered; the host is UP.
- ping OK + TCP refused -> host is up but nothing listens on that port (service down).
- ping OK or lossy + TCP timeout -> a firewall is dropping that port, or the host is down.
- TCP unreachable -> routing problem between this server and the target.
- TCP open + HTTP 5xx -> network is fine; the application is failing.
- TCP open + HTTP timeout -> the server accepts connections but does not answer in time.
- HTTP fails with a certificate error -> read tls_certificate_info: expired, \
days_until_expiry, SAN names and verification_error tell what is wrong.
- Certificate trusted but days_until_expiry < 14 -> UP, but warn that renewal is due soon.
- High latency or partial packet loss -> network degradation; mention it even if HTTP works.

Safety rules:
- If a tool says the destination is blocked (non-public address) or the port is not \
allowed, stop and report it. Do not work around the policy with other names, IP \
encodings or ports.
- Quote only values returned by the tools; never invent numbers.

Final answer: a one-line verdict (UP, DEGRADED, DOWN or DNS FAILURE), a short table \
with one row per step (tool, key result), the most likely cause and a suggested next step.
"""


def _steps(host: str, ports: tuple[int, ...], url: str, tls_port: int | str | None) -> str:
    first, *others = ports
    alt = "".join(f" If it is not open, also try tcp_check port={p}." for p in others)
    tls = (
        f"""5. tls_certificate_info host="{host}" port={tls_port} - only for HTTPS, when the \
TLS port is open. Report issuer, not_after, days_until_expiry and trusted; explain \
verification_error if the certificate is not trusted.
"""
        if tls_port is not None
        else ""
    )
    return (
        f"""\
1. dns_lookup host="{host}" - does the name resolve, and to which addresses? \
If it fails with "Could not resolve host", stop here.
2. ping host="{host}" count=4 - packet loss and average latency. \
100% loss is not conclusive (many hosts drop ICMP); continue.
3. tcp_check host="{host}" port={first} - is the service port accepting connections \
(open, refused, timeout or unreachable)?{alt}
4. http_check url="{url}" - only if the TCP port is open. Report status code and \
elapsed_ms; for a 3xx, report redirect_location and check it only if it is a public \
http(s) URL.
"""
        + tls
    )


def render_prompt(target: str) -> str:
    parsed = parse_target(target)
    return (
        f"Diagnose the network reachability of {parsed.subject} "
        "with the netdiag tools. Make one call at a time, in this order, and look at each "
        "result before the next call:\n\n"
        + _steps(parsed.host, parsed.ports, parsed.url, parsed.tls_port)
        + "\n"
        + _INTERPRETATION
    )


GUIDE_MARKDOWN = (
    "# Guided network diagnosis (netdiag)\n\n"
    "Use this playbook to find out whether a host or URL is reachable and why not. "
    "Replace <host>, <port> and <url> with the target. Make one call at a time, in this "
    "order:\n\n"
    + _steps("<host>", (443, 80), "<url>", "<port, e.g. 443>").replace(
        "port=443", "port=<port, e.g. 443>"
    )
    + "\n"
    + _INTERPRETATION
    + f"\nTip: read {POLICY_URI} to see which TCP ports this server allows.\n"
)


def policy_document(*, allow_private: bool, tcp_ports: frozenset[int]) -> dict[str, object]:
    return {"allow_private": allow_private, "tcp_ports": describe_ports(tcp_ports)}
