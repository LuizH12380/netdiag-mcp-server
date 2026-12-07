"""Validação de formato e limites dos parâmetros das ferramentas.

Nada aqui acessa a rede. Tudo que passa por estas funções é seguro para ser
usado como argumento de processo (sem shell) ou em uma requisição HTTP.
"""

from __future__ import annotations

import ipaddress
import re
from typing import NamedTuple
from urllib.parse import urlsplit

from .errors import InvalidInputError

MAX_HOST_LENGTH = 253
MAX_URL_LENGTH = 2048
MIN_COUNT, MAX_COUNT, DEFAULT_COUNT = 1, 10, 4
MIN_TIMEOUT_SECONDS, MAX_TIMEOUT_SECONDS, DEFAULT_TIMEOUT_SECONDS = 1, 10, 5
MIN_PORT, MAX_PORT = 1, 65535
ALLOWED_SCHEMES = frozenset({"http", "https"})

_LABEL = r"(?!-)[a-z0-9-]{1,63}(?<!-)"
_HOSTNAME_RE = re.compile(rf"{_LABEL}(?:\.{_LABEL})*")
_HOST_HINT = "Use a hostname like 'example.com' or an IP address like '8.8.8.8'."
_URL_HINT = "Use an absolute http(s) URL like 'https://example.com/'."


class ValidatedUrl(NamedTuple):
    url: str
    scheme: str
    host: str
    port: int | None


def _invalid_host(host: object, reason: str) -> InvalidInputError:
    return InvalidInputError(f"Invalid host {host!r}: {reason}. {_HOST_HINT}")


def _invalid_url(url: object, reason: str) -> InvalidInputError:
    return InvalidInputError(f"Invalid URL {url!r}: {reason}. {_URL_HINT}")


def validate_host(host: str) -> str:
    """Retorna o host normalizado (minúsculo, sem ponto final, IP canônico)."""
    if not isinstance(host, str):
        raise _invalid_host(host, "must be a string")
    candidate = host.strip(" ")
    if not candidate:
        raise _invalid_host(host, "must not be empty")
    if not candidate.isascii() or not candidate.isprintable():
        raise _invalid_host(host, "only printable ASCII characters are allowed")
    if "%" in candidate:
        raise _invalid_host(host, "IPv6 zone identifiers are not supported")
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        pass
    candidate = candidate.lower()
    if candidate.endswith("."):
        candidate = candidate[:-1]
    if len(candidate) > MAX_HOST_LENGTH:
        raise _invalid_host(host, f"must have at most {MAX_HOST_LENGTH} characters")
    if not _HOSTNAME_RE.fullmatch(candidate):
        raise _invalid_host(
            host,
            "expected dot-separated labels of letters, digits and hyphens "
            "(not starting or ending with a hyphen, max 63 characters each)",
        )
    return candidate


def validate_url(url: str) -> ValidatedUrl:
    if not isinstance(url, str):
        raise _invalid_url(url, "must be a string")
    if len(url) > MAX_URL_LENGTH:
        raise _invalid_url(url[:60] + "...", f"must have at most {MAX_URL_LENGTH} characters")
    if not url.isascii() or not url.isprintable() or " " in url:
        raise _invalid_url(url, "must not contain spaces, control or non-ASCII characters")
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise _invalid_url(url, "only the http and https schemes are allowed")
    if parts.username is not None or parts.password is not None:
        raise _invalid_url(url, "URLs with embedded credentials are not allowed")
    if not parts.hostname:
        raise _invalid_url(url, "missing host")
    try:
        port = parts.port
    except ValueError as exc:
        raise _invalid_url(url, "invalid port (expected 1-65535)") from exc
    if port == 0:
        raise _invalid_url(url, "invalid port (expected 1-65535)")
    try:
        host = validate_host(parts.hostname)
    except InvalidInputError as exc:
        raise _invalid_url(url, f"invalid host {parts.hostname!r}") from exc
    return ValidatedUrl(url=url, scheme=scheme, host=host, port=port)


def _validate_bounded_number(
    name: str, value: object, low: int, high: int, *, integer: bool
) -> int | float:
    allowed = (int,) if integer else (int, float)
    if isinstance(value, bool) or not isinstance(value, allowed) or not low <= value <= high:
        kind = "an integer" if integer else "a number"
        raise InvalidInputError(
            f"Invalid {name} {value!r}: must be {kind} between {low} and {high}."
        )
    return value


def validate_count(count: int) -> int:
    return int(_validate_bounded_number("count", count, MIN_COUNT, MAX_COUNT, integer=True))


def validate_timeout(timeout_seconds: float) -> float:
    return float(
        _validate_bounded_number(
            "timeout_seconds",
            timeout_seconds,
            MIN_TIMEOUT_SECONDS,
            MAX_TIMEOUT_SECONDS,
            integer=False,
        )
    )


def validate_port(port: int) -> int:
    return int(_validate_bounded_number("port", port, MIN_PORT, MAX_PORT, integer=True))
