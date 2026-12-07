"""Política de destinos: por padrão só endereços públicos (globais) podem ser sondados,
e o `tcp_check` só alcança portas da allowlist."""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable, Mapping

from .errors import BlockedDestinationError, BlockedPortError

ALLOW_PRIVATE_ENV = "NETDIAG_ALLOW_PRIVATE"
TCP_PORTS_ENV = "NETDIAG_TCP_PORTS"
DEFAULT_TCP_PORTS = frozenset({22, 25, 53, 80, 110, 143, 443, 465, 587, 993, 995, 8080, 8443})
_TRUTHY = frozenset({"1", "true", "yes", "on"})
_PRIVATE_NETWORKS = tuple(
    ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")
)


def allow_private_from_env(environ: Mapping[str, str]) -> bool:
    """Só valores explicitamente verdadeiros liberam destinos não públicos (falha segura)."""
    return environ.get(ALLOW_PRIVATE_ENV, "").strip().lower() in _TRUTHY


def classify_address(address: str) -> str | None:
    """Retorna None para endereço público ou a categoria que o torna não público."""
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip.is_unspecified:
        return "unspecified"
    if ip.is_loopback:
        return "loopback"
    if ip.is_link_local:
        return "link-local"
    if ip.is_multicast:
        return "multicast"
    if any(ip in net for net in _PRIVATE_NETWORKS if net.version == ip.version):
        return "private"
    if ip.is_reserved:
        return "reserved"
    if not ip.is_global:
        return "non-public"
    return None


def ensure_destination_allowed(
    target: str, addresses: Iterable[str], *, allow_private: bool
) -> None:
    """Bloqueia o destino se QUALQUER endereço resolvido não for público."""
    if allow_private:
        return
    for address in addresses:
        category = classify_address(address)
        if category is not None:
            raise BlockedDestinationError(
                f"Destination {target!r} is blocked: it resolves to non-public address "
                f"{address} ({category}). This server only probes public Internet addresses "
                f"by default; the server operator can set {ALLOW_PRIVATE_ENV}=1 to allow "
                "private, loopback and link-local targets."
            )


def _parse_port(text: str) -> int | None:
    if not text.isdigit():
        return None
    port = int(text)
    return port if 1 <= port <= 65535 else None


def parse_port_allowlist(value: str | None) -> frozenset[int]:
    """Lê `22,443,8000-8100`. Vazio usa o padrão; qualquer item inválido levanta ValueError
    (falha segura: nunca cai para uma lista mais ampla)."""
    if value is None or not value.strip():
        return DEFAULT_TCP_PORTS
    ports: set[int] = set()
    for raw in value.split(","):
        item = raw.strip()
        bounds = [_parse_port(part.strip()) for part in item.split("-")]
        if len(bounds) == 1 and bounds[0] is not None:
            ports.add(bounds[0])
        elif len(bounds) == 2 and None not in bounds and bounds[0] <= bounds[1]:
            ports.update(range(bounds[0], bounds[1] + 1))
        else:
            raise ValueError(
                f"Invalid {TCP_PORTS_ENV} item {item!r}: use comma-separated ports and "
                "ranges between 1 and 65535, e.g. '22,443,8000-8100'."
            )
    return frozenset(ports)


def tcp_ports_from_env(environ: Mapping[str, str]) -> frozenset[int]:
    return parse_port_allowlist(environ.get(TCP_PORTS_ENV))


def describe_ports(ports: Iterable[int]) -> str:
    """Forma compacta e ordenada: {80, 443, 8000, 8001} -> '80,443,8000-8001'."""
    parts: list[str] = []
    ordered = sorted(ports)
    i = 0
    while i < len(ordered):
        j = i
        while j + 1 < len(ordered) and ordered[j + 1] == ordered[j] + 1:
            j += 1
        parts.append(str(ordered[i]) if i == j else f"{ordered[i]}-{ordered[j]}")
        i = j + 1
    return ",".join(parts)


def ensure_port_allowed(port: int, allowed: frozenset[int]) -> None:
    if port not in allowed:
        raise BlockedPortError(
            f"TCP port {port} is not allowed by this server. Allowed ports: "
            f"{describe_ports(allowed)}. Pick one of them; the server operator can change "
            f"the list with {TCP_PORTS_ENV} (e.g. '22,443,8000-8100')."
        )
