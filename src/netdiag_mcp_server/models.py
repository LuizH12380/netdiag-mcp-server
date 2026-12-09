"""Resultados estruturados das ferramentas (viram `structuredContent` no MCP)."""

from typing import Literal

from pydantic import BaseModel, Field


class DnsLookupResult(BaseModel):
    host: str = Field(description="Normalized host that was resolved.")
    addresses: list[str] = Field(description="Resolved IPv4/IPv6 addresses, resolver order.")


class PingResult(BaseModel):
    host: str = Field(description="Normalized host requested by the caller.")
    address: str = Field(description="IP address that was actually pinged.")
    transmitted: int = Field(description="ICMP echo requests sent.")
    received: int = Field(description="ICMP echo replies received.")
    packet_loss_percent: float = Field(description="Packet loss, 0-100.")
    rtt_min_ms: float | None = Field(description="Minimum round-trip time in ms (null if none).")
    rtt_avg_ms: float | None = Field(description="Average round-trip time in ms (null if none).")
    rtt_max_ms: float | None = Field(description="Maximum round-trip time in ms (null if none).")


class HttpCheckResult(BaseModel):
    url: str = Field(description="URL that was requested.")
    address: str = Field(
        description="IP address that was contacted (the one approved by the policy; the "
        "name is not resolved again)."
    )
    status_code: int = Field(description="HTTP status code returned by the server.")
    reason: str = Field(description="HTTP reason phrase.")
    elapsed_ms: float = Field(description="Time until response headers were received, in ms.")
    redirect_location: str | None = Field(
        description="Location header for 3xx responses (redirects are not followed)."
    )


class TcpCheckResult(BaseModel):
    host: str = Field(description="Normalized host requested by the caller.")
    address: str = Field(description="IP address the TCP handshake was attempted against.")
    port: int = Field(description="TCP port that was checked.")
    status: Literal["open", "refused", "timeout", "unreachable"] = Field(
        description="open: handshake completed; refused: the host answered with a reset "
        "(nothing listening); timeout: no answer (often a firewall dropping packets); "
        "unreachable: the network or host could not be reached."
    )
    elapsed_ms: float | None = Field(
        description="Handshake time in ms when status is open, otherwise null."
    )
    detail: str | None = Field(description="Why the port is not open (null when open).")


class TlsCertificateResult(BaseModel):
    host: str = Field(description="Normalized host requested by the caller (sent as TLS SNI).")
    address: str = Field(description="IP address the TLS handshake was made with.")
    port: int = Field(description="TCP port of the TLS service.")
    subject: str = Field(description="Certificate subject (RFC 4514), e.g. 'CN=example.com'.")
    issuer: str = Field(description="Certificate issuer (RFC 4514), i.e. the CA that signed it.")
    serial_number: str = Field(description="Certificate serial number in hexadecimal.")
    not_before: str = Field(description="Start of validity, ISO 8601 UTC.")
    not_after: str = Field(description="End of validity (expiry), ISO 8601 UTC.")
    days_until_expiry: int = Field(
        description="Whole days until not_after; negative when the certificate has expired."
    )
    expired: bool = Field(description="True when the current time is past not_after.")
    san_dns_names: list[str] = Field(description="DNS names in subjectAltName.")
    san_ip_addresses: list[str] = Field(description="IP addresses in subjectAltName.")
    tls_version: str = Field(description="Negotiated protocol, e.g. 'TLSv1.3'.")
    trusted: bool = Field(
        description="True when the chain is trusted by the server's system CA store and the "
        "certificate is valid for host."
    )
    verification_error: str | None = Field(
        description="Why the certificate is not trusted (null when trusted)."
    )
