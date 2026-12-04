"""Resultados estruturados das ferramentas (viram `structuredContent` no MCP)."""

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
    status_code: int = Field(description="HTTP status code returned by the server.")
    reason: str = Field(description="HTTP reason phrase.")
    elapsed_ms: float = Field(description="Time until response headers were received, in ms.")
    redirect_location: str | None = Field(
        description="Location header for 3xx responses (redirects are not followed)."
    )
