"""Dublês das dependências de rede do núcleo (nenhum teste acessa a rede externa)."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field

from netdiag_mcp_server.tls import TlsHandshake

from netdiag_mcp_server.probes import CommandResult, HttpResponse

IPUTILS_OK = """\
PING 8.8.8.8 (8.8.8.8) 56(84) bytes of data.
64 bytes from 8.8.8.8: icmp_seq=1 ttl=118 time=10.1 ms
64 bytes from 8.8.8.8: icmp_seq=2 ttl=118 time=12.4 ms
64 bytes from 8.8.8.8: icmp_seq=3 ttl=118 time=15.0 ms

--- 8.8.8.8 ping statistics ---
3 packets transmitted, 3 received, 0% packet loss, time 2003ms
rtt min/avg/max/mdev = 10.100/12.500/15.000/2.000 ms
"""

IPUTILS_NO_REPLY = """\
PING 1.1.1.1 (1.1.1.1) 56(84) bytes of data.

--- 1.1.1.1 ping statistics ---
4 packets transmitted, 0 received, 100% packet loss, time 3060ms
"""

BSD_PARTIAL = """\
PING 1.1.1.1 (1.1.1.1): 56 data bytes
64 bytes from 1.1.1.1: icmp_seq=0 ttl=57 time=20.000 ms

--- 1.1.1.1 ping statistics ---
2 packets transmitted, 1 packets received, 50.0% packet loss
round-trip min/avg/max/stddev = 20.000/20.000/20.000/0.000 ms
"""


@dataclass
class FakeResolver:
    table: dict[str, list[str]] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)

    def __call__(self, host: str) -> list[str]:
        self.calls.append(host)
        if host not in self.table:
            raise OSError(-2, "Name or service not known")
        return list(self.table[host])


@dataclass
class FakeRunner:
    result: CommandResult | None = None
    error: BaseException | None = None
    calls: list[tuple[list[str], float]] = field(default_factory=list)

    def __call__(self, argv: Sequence[str], timeout: float) -> CommandResult:
        self.calls.append((list(argv), timeout))
        if self.error is not None:
            raise self.error
        assert self.result is not None
        return self.result


@dataclass
class FakeFetcher:
    response: HttpResponse | None = None
    error: BaseException | None = None
    calls: list[tuple[str, str, float]] = field(default_factory=list)

    def __call__(self, url: str, address: str, timeout: float) -> HttpResponse:
        self.calls.append((url, address, timeout))
        if self.error is not None:
            raise self.error
        assert self.response is not None
        return self.response


@dataclass
class FakeConnector:
    """Simula o handshake TCP: sucesso por padrão ou levanta `error`."""

    error: BaseException | None = None
    calls: list[tuple[str, int, float]] = field(default_factory=list)

    def __call__(self, address: str, port: int, timeout: float) -> None:
        self.calls.append((address, port, timeout))
        if self.error is not None:
            raise self.error


class FakeClock:
    """Relógio determinístico: cada leitura avança `step` segundos."""

    def __init__(self, step: float = 0.12) -> None:
        self.now = 100.0
        self.step = step

    def __call__(self) -> float:
        value = self.now
        self.now += self.step
        return value


def timeout_expired(argv: list[str], timeout: float) -> subprocess.TimeoutExpired:
    return subprocess.TimeoutExpired(argv, timeout)


@dataclass
class FakeTlsFetcher:
    """Simula o handshake TLS: devolve `result` ou levanta `error`."""

    result: TlsHandshake | None = None
    error: BaseException | None = None
    calls: list[tuple[str, str, int, float]] = field(default_factory=list)

    def __call__(self, host: str, address: str, port: int, timeout: float) -> TlsHandshake:
        self.calls.append((host, address, port, timeout))
        if self.error is not None:
            raise self.error
        assert self.result is not None
        return self.result
