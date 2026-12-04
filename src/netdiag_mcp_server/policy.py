"""Política de destinos: por padrão só endereços públicos (globais) podem ser sondados."""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable, Mapping

from .errors import BlockedDestinationError

ALLOW_PRIVATE_ENV = "NETDIAG_ALLOW_PRIVATE"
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
