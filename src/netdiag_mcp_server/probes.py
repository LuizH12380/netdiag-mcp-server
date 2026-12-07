"""Sondas de diagnóstico (DNS, ping, TCP, HTTP) com dependências injetáveis.

`NetDiag` aplica sempre a mesma sequência: validar entrada -> resolver ->
aplicar a política de destinos -> executar a sonda com limites.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from typing import NamedTuple

from .errors import ProbeError, ResolutionError
from .models import DnsLookupResult, HttpCheckResult, PingResult, TcpCheckResult
from .policy import DEFAULT_TCP_PORTS, ensure_destination_allowed, ensure_port_allowed
from .validation import (
    DEFAULT_COUNT,
    DEFAULT_TIMEOUT_SECONDS,
    validate_count,
    validate_host,
    validate_port,
    validate_timeout,
    validate_url,
)

PING_REPLY_TIMEOUT_SECONDS = 2
PING_EXTRA_SECONDS = 5
USER_AGENT = "netdiag-mcp-server/0.2 (+https://github.com/LuizH12380/netdiag-mcp-server)"


class CommandResult(NamedTuple):
    returncode: int
    stdout: str
    stderr: str


class HttpResponse(NamedTuple):
    status: int
    reason: str
    location: str | None


Resolver = Callable[[str], list[str]]
Runner = Callable[[Sequence[str], float], CommandResult]
Fetcher = Callable[[str, float], HttpResponse]
Connector = Callable[[str, int, float], None]
Clock = Callable[[], float]


# --- Adaptadores reais -------------------------------------------------------


def system_resolve(host: str) -> list[str]:
    """Resolve via getaddrinfo do sistema. Levanta OSError em caso de falha."""
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    return [str(info[4][0]).split("%", 1)[0] for info in infos]


def run_command(argv: Sequence[str], timeout: float) -> CommandResult:
    """Executa SEM shell, com argumentos em lista e timeout (o processo é morto ao expirar)."""
    completed = subprocess.run(  # noqa: S603 - argv é lista validada, sem shell
        list(argv), capture_output=True, text=True, timeout=timeout, check=False, shell=False
    )
    return CommandResult(completed.returncode, completed.stdout, completed.stderr)


def socket_connect(address: str, port: int, timeout: float) -> None:
    """Completa um handshake TCP com o IP informado e fecha a conexão (nada é enviado)."""
    with socket.create_connection((address, port), timeout=timeout):
        pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def urllib_fetch(url: str, timeout: float) -> HttpResponse:
    """GET único, sem seguir redirecionamentos e sem ler o corpo."""
    request = urllib.request.Request(url, method="GET", headers={"User-Agent": USER_AGENT})  # noqa: S310
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            return HttpResponse(response.status, response.reason, response.headers.get("Location"))
    except urllib.error.HTTPError as exc:
        with exc:
            return HttpResponse(exc.code, str(exc.reason), exc.headers.get("Location"))
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise TimeoutError(str(exc.reason)) from exc
        if isinstance(exc.reason, OSError):
            raise exc.reason from exc
        raise


# --- Parser do ping ----------------------------------------------------------

_PACKETS_RE = re.compile(r"(\d+) packets transmitted, (\d+) (?:packets )?received")
_LOSS_RE = re.compile(r"([\d.]+)% packet loss")
_RTT_RE = re.compile(r"(?:rtt|round-trip) [\w/]+ = ([\d.]+)/([\d.]+)/([\d.]+)")


class PingStats(NamedTuple):
    transmitted: int
    received: int
    packet_loss_percent: float
    rtt_min_ms: float | None
    rtt_avg_ms: float | None
    rtt_max_ms: float | None


def parse_ping_output(output: str) -> PingStats:
    """Lê o resumo do ping (iputils no Linux ou BSD/macOS)."""
    packets = _PACKETS_RE.search(output)
    loss = _LOSS_RE.search(output)
    if not packets or not loss:
        raise ProbeError("Could not parse the output of the system 'ping' command.")
    rtt = _RTT_RE.search(output)
    rtt_values = tuple(float(v) for v in rtt.groups()) if rtt else (None, None, None)
    return PingStats(int(packets[1]), int(packets[2]), float(loss[1]), *rtt_values)


# --- Fachada -----------------------------------------------------------------


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


class NetDiag:
    def __init__(
        self,
        *,
        resolver: Resolver = system_resolve,
        runner: Runner = run_command,
        fetcher: Fetcher = urllib_fetch,
        connector: Connector = socket_connect,
        clock: Clock = time.perf_counter,
        allow_private: bool = False,
        tcp_ports: frozenset[int] = DEFAULT_TCP_PORTS,
    ) -> None:
        self._resolver = resolver
        self._runner = runner
        self._fetcher = fetcher
        self._connector = connector
        self._clock = clock
        self.allow_private = allow_private
        self.tcp_ports = tcp_ports

    def _resolve_allowed(self, host: str) -> list[str]:
        """Resolve um host JÁ validado e aplica a política. Retorna endereços únicos."""
        if _is_ip(host):
            addresses = [host]
        else:
            try:
                raw = self._resolver(host)
            except OSError as exc:
                detail = exc.strerror or str(exc)
                raise ResolutionError(
                    f"Could not resolve host {host!r}: {detail}. "
                    "Check the spelling of the name or try another one."
                ) from exc
            addresses = list(dict.fromkeys(raw))
            if not addresses:
                raise ResolutionError(
                    f"Could not resolve host {host!r}: the resolver returned no addresses."
                )
        ensure_destination_allowed(host, addresses, allow_private=self.allow_private)
        return addresses

    def dns_lookup(self, host: str) -> DnsLookupResult:
        normalized = validate_host(host)
        return DnsLookupResult(host=normalized, addresses=self._resolve_allowed(normalized))

    def ping(self, host: str, count: int = DEFAULT_COUNT) -> PingResult:
        normalized = validate_host(host)
        count = validate_count(count)
        address = self._resolve_allowed(normalized)[0]
        argv = ["ping", "-n", "-c", str(count), "-W", str(PING_REPLY_TIMEOUT_SECONDS), address]
        total_timeout = count + PING_REPLY_TIMEOUT_SECONDS + PING_EXTRA_SECONDS
        try:
            result = self._runner(argv, total_timeout)
        except FileNotFoundError as exc:
            raise ProbeError(
                "The 'ping' command is not available on the server host; "
                "install iputils-ping (Linux) or use dns_lookup/http_check instead."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise ProbeError(
                f"ping to {normalized!r} timed out after {total_timeout}s and was stopped."
            ) from exc
        if result.returncode not in (0, 1):
            detail = (result.stderr or result.stdout).strip() or f"exit code {result.returncode}"
            raise ProbeError(f"ping to {normalized!r} failed: {detail}")
        stats = parse_ping_output(result.stdout)
        return PingResult(host=normalized, address=address, **stats._asdict())

    def http_check(
        self, url: str, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    ) -> HttpCheckResult:
        target = validate_url(url)
        timeout = validate_timeout(timeout_seconds)
        self._resolve_allowed(target.host)
        started = self._clock()
        try:
            response = self._fetcher(target.url, timeout)
        except TimeoutError as exc:
            raise ProbeError(
                f"HTTP check to {target.url!r} timed out after {timeout:g}s. "
                "The server may be down or slow; retry with a larger timeout_seconds (max 10)."
            ) from exc
        except OSError as exc:
            detail = exc.strerror or str(exc) or type(exc).__name__
            raise ProbeError(f"HTTP check to {target.url!r} failed: {detail}") from exc
        elapsed_ms = round((self._clock() - started) * 1000, 1)
        return HttpCheckResult(
            url=target.url,
            status_code=response.status,
            reason=response.reason,
            elapsed_ms=elapsed_ms,
            redirect_location=response.location,
        )

    def tcp_check(
        self, host: str, port: int, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    ) -> TcpCheckResult:
        normalized = validate_host(host)
        port = validate_port(port)
        timeout = validate_timeout(timeout_seconds)
        ensure_port_allowed(port, self.tcp_ports)
        address = self._resolve_allowed(normalized)[0]
        base = {"host": normalized, "address": address, "port": port}
        started = self._clock()
        try:
            self._connector(address, port, timeout)
        except ConnectionRefusedError as exc:
            detail = exc.strerror or "Connection refused"
            return TcpCheckResult(**base, status="refused", elapsed_ms=None, detail=detail)
        except TimeoutError:
            detail = f"No answer within {timeout:g}s (port filtered or host down)."
            return TcpCheckResult(**base, status="timeout", elapsed_ms=None, detail=detail)
        except OSError as exc:
            detail = exc.strerror or str(exc) or type(exc).__name__
            return TcpCheckResult(**base, status="unreachable", elapsed_ms=None, detail=detail)
        elapsed_ms = round((self._clock() - started) * 1000, 1)
        return TcpCheckResult(**base, status="open", elapsed_ms=elapsed_ms, detail=None)
