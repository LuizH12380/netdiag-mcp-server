import subprocess

import pytest

from netdiag_mcp_server.errors import (
    BlockedDestinationError,
    BlockedPortError,
    InvalidInputError,
    ProbeError,
    ResolutionError,
)
from netdiag_mcp_server.policy import DEFAULT_TCP_PORTS
from netdiag_mcp_server.probes import (
    PING_REPLY_TIMEOUT_SECONDS,
    CommandResult,
    HttpResponse,
    NetDiag,
    parse_ping_output,
)

from .fakes import (
    BSD_PARTIAL,
    IPUTILS_NO_REPLY,
    IPUTILS_OK,
    FakeClock,
    FakeFetcher,
    FakeResolver,
    FakeRunner,
)

PUBLIC_TABLE = {
    "example.com": ["93.184.215.14", "2606:2800:21f:cb07:6820:80da:af6b:8b2c"],
    "dns.google": ["8.8.8.8", "8.8.4.4", "8.8.8.8"],
    "intranet.example": ["10.0.0.5"],
    "mixed.example": ["8.8.8.8", "192.168.1.10"],
}


def make(allow_private=False, runner=None, fetcher=None, resolver=None, tcp_ports=None):
    return NetDiag(
        resolver=resolver or FakeResolver(dict(PUBLIC_TABLE)),
        runner=runner or FakeRunner(CommandResult(0, IPUTILS_OK, "")),
        fetcher=fetcher or FakeFetcher(HttpResponse(200, "OK", None)),
        clock=FakeClock(step=0.12),
        allow_private=allow_private,
        tcp_ports=tcp_ports or DEFAULT_TCP_PORTS,
    )


class TestDnsLookup:
    def test_returns_unique_addresses_in_resolver_order(self):
        assert make().dns_lookup("dns.google").model_dump() == {
            "host": "dns.google",
            "addresses": ["8.8.8.8", "8.8.4.4"],
        }

    def test_ipv4_and_ipv6(self):
        result = make().dns_lookup("Example.com")
        assert result.host == "example.com"
        assert result.addresses == PUBLIC_TABLE["example.com"]

    def test_ip_literal_does_not_hit_resolver(self):
        resolver = FakeResolver({})
        result = make(resolver=resolver).dns_lookup("1.1.1.1")
        assert result.addresses == ["1.1.1.1"]
        assert resolver.calls == []

    def test_unknown_name(self):
        with pytest.raises(ResolutionError, match=r"^Could not resolve host 'nope\.example'"):
            make().dns_lookup("nope.example")

    def test_empty_answer_is_resolution_error(self):
        with pytest.raises(ResolutionError):
            make(resolver=FakeResolver({"empty.example": []})).dns_lookup("empty.example")

    def test_internal_name_is_blocked(self):
        with pytest.raises(BlockedDestinationError):
            make().dns_lookup("intranet.example")

    def test_invalid_host_never_reaches_resolver(self):
        resolver = FakeResolver(dict(PUBLIC_TABLE))
        with pytest.raises(InvalidInputError):
            make(resolver=resolver).dns_lookup("example.com; id")
        assert resolver.calls == []


class TestPing:
    def test_success_parses_summary_and_uses_argv_list(self):
        runner = FakeRunner(CommandResult(0, IPUTILS_OK, ""))
        result = make(runner=runner).ping("dns.google", count=3)
        assert result.model_dump() == {
            "host": "dns.google",
            "address": "8.8.8.8",
            "transmitted": 3,
            "received": 3,
            "packet_loss_percent": 0.0,
            "rtt_min_ms": 10.1,
            "rtt_avg_ms": 12.5,
            "rtt_max_ms": 15.0,
        }
        argv, timeout = runner.calls[0]
        assert argv == ["ping", "-n", "-c", "3", "-W", str(PING_REPLY_TIMEOUT_SECONDS), "8.8.8.8"]
        assert timeout == 3 + PING_REPLY_TIMEOUT_SECONDS + 5

    def test_spec_argv_example(self):
        runner = FakeRunner(CommandResult(0, IPUTILS_OK, ""))
        make(runner=runner).ping("dns.google", count=2)
        assert runner.calls[0][0] == ["ping", "-n", "-c", "2", "-W", "2", "8.8.8.8"]

    def test_default_count_is_4(self):
        runner = FakeRunner(CommandResult(0, IPUTILS_OK, ""))
        make(runner=runner).ping("8.8.8.8")
        assert runner.calls[0][0][3] == "4"

    def test_no_reply_is_a_result_not_an_error(self):
        runner = FakeRunner(CommandResult(1, IPUTILS_NO_REPLY, ""))
        result = make(runner=runner).ping("1.1.1.1")
        assert result.transmitted == 4
        assert result.received == 0
        assert result.packet_loss_percent == 100.0
        assert result.rtt_min_ms is None
        assert result.rtt_avg_ms is None
        assert result.rtt_max_ms is None

    @pytest.mark.parametrize("host", ["example.com; rm -rf ~", "-f", "$(id)"])
    def test_invalid_host_runs_nothing(self, host):
        runner = FakeRunner(CommandResult(0, IPUTILS_OK, ""))
        with pytest.raises(InvalidInputError, match=r"^Invalid host"):
            make(runner=runner).ping(host)
        assert runner.calls == []

    @pytest.mark.parametrize("count", [0, 11, 1000])
    def test_count_out_of_bounds_runs_nothing(self, count):
        runner = FakeRunner(CommandResult(0, IPUTILS_OK, ""))
        with pytest.raises(InvalidInputError):
            make(runner=runner).ping("8.8.8.8", count=count)
        assert runner.calls == []

    @pytest.mark.parametrize("host", ["intranet.example", "mixed.example", "127.0.0.1"])
    def test_non_public_destination_runs_nothing(self, host):
        runner = FakeRunner(CommandResult(0, IPUTILS_OK, ""))
        with pytest.raises(BlockedDestinationError):
            make(runner=runner).ping(host)
        assert runner.calls == []

    def test_allow_private(self):
        runner = FakeRunner(CommandResult(0, IPUTILS_OK, ""))
        make(runner=runner, allow_private=True).ping("192.168.1.1", count=1)
        assert runner.calls[0][0][-1] == "192.168.1.1"

    def test_missing_ping_binary(self):
        runner = FakeRunner(error=FileNotFoundError(2, "No such file", "ping"))
        with pytest.raises(ProbeError, match="'ping' command is not available"):
            make(runner=runner).ping("8.8.8.8")

    def test_hung_process_times_out(self):
        runner = FakeRunner(error=subprocess.TimeoutExpired(["ping"], 11))
        with pytest.raises(ProbeError, match="timed out"):
            make(runner=runner).ping("8.8.8.8")

    def test_ping_error_exit_code_reports_stderr(self):
        runner = FakeRunner(CommandResult(2, "", "ping: connect: Network is unreachable\n"))
        with pytest.raises(ProbeError, match="Network is unreachable"):
            make(runner=runner).ping("8.8.8.8")


class TestParsePingOutput:
    def test_bsd_format(self):
        stats = parse_ping_output(BSD_PARTIAL)
        assert stats == (2, 1, 50.0, 20.0, 20.0, 20.0)

    def test_unparseable_output(self):
        with pytest.raises(ProbeError, match="Could not parse"):
            parse_ping_output("garbage")


class TestHttpCheck:
    def test_success(self):
        fetcher = FakeFetcher(HttpResponse(200, "OK", None))
        result = make(fetcher=fetcher).http_check("https://example.com/")
        assert result.model_dump() == {
            "url": "https://example.com/",
            "address": "93.184.215.14",
            "status_code": 200,
            "reason": "OK",
            "elapsed_ms": 120.0,
            "redirect_location": None,
        }
        assert fetcher.calls == [("https://example.com/", "93.184.215.14", 5.0)]

    def test_connects_to_validated_ip_without_second_resolution(self):
        resolver = FakeResolver(dict(PUBLIC_TABLE))
        fetcher = FakeFetcher(HttpResponse(200, "OK", None))
        make(fetcher=fetcher, resolver=resolver).http_check("http://dns.google/")
        assert fetcher.calls == [("http://dns.google/", "8.8.8.8", 5.0)]
        assert resolver.calls == ["dns.google"]

    def test_ipv6_literal_url_is_contacted_directly(self):
        resolver = FakeResolver({})
        fetcher = FakeFetcher(HttpResponse(200, "OK", None))
        result = make(fetcher=fetcher, resolver=resolver).http_check("https://[2001:4860::8888]/")
        assert result.address == "2001:4860::8888"
        assert resolver.calls == []

    @pytest.mark.parametrize(
        "url", ["http://example.com:6379/", "https://example.com:3306/x", "http://example.com:1/"]
    )
    def test_port_outside_allowlist_is_refused_before_resolution(self, url):
        resolver = FakeResolver(dict(PUBLIC_TABLE))
        fetcher = FakeFetcher(HttpResponse(200, "OK", None))
        with pytest.raises(BlockedPortError, match="NETDIAG_TCP_PORTS"):
            make(fetcher=fetcher, resolver=resolver).http_check(url)
        assert resolver.calls == []
        assert fetcher.calls == []

    @pytest.mark.parametrize(
        ("url", "allowed"),
        [("http://example.com/", False), ("https://example.com/", True)],
    )
    def test_scheme_default_port_is_checked(self, url, allowed):
        fetcher = FakeFetcher(HttpResponse(200, "OK", None))
        netdiag = make(fetcher=fetcher, tcp_ports=frozenset({443}))
        if allowed:
            assert netdiag.http_check(url).status_code == 200
        else:
            with pytest.raises(BlockedPortError, match="port 80 "):
                netdiag.http_check(url)

    def test_allowed_custom_port(self):
        fetcher = FakeFetcher(HttpResponse(200, "OK", None))
        make(fetcher=fetcher).http_check("https://example.com:8443/")
        assert fetcher.calls[0][1] == "93.184.215.14"

    def test_custom_timeout(self):
        fetcher = FakeFetcher(HttpResponse(200, "OK", None))
        make(fetcher=fetcher).http_check("https://example.com/", timeout_seconds=2)
        assert fetcher.calls[0][2] == 2.0

    def test_http_error_status_is_a_result(self):
        fetcher = FakeFetcher(HttpResponse(503, "Service Unavailable", None))
        assert make(fetcher=fetcher).http_check("https://example.com/").status_code == 503

    def test_redirect_is_reported_not_followed(self):
        fetcher = FakeFetcher(HttpResponse(301, "Moved Permanently", "https://www.example.com/"))
        result = make(fetcher=fetcher).http_check("https://example.com/")
        assert result.status_code == 301
        assert result.redirect_location == "https://www.example.com/"
        assert len(fetcher.calls) == 1

    def test_timeout(self):
        fetcher = FakeFetcher(error=TimeoutError("timed out"))
        with pytest.raises(ProbeError, match=r"timed out after 5s"):
            make(fetcher=fetcher).http_check("https://example.com/")

    def test_connection_error(self):
        fetcher = FakeFetcher(error=ConnectionRefusedError(111, "Connection refused"))
        with pytest.raises(ProbeError, match="Connection refused"):
            make(fetcher=fetcher).http_check("https://example.com/")

    @pytest.mark.parametrize(
        "url",
        ["file:///etc/passwd", "https://user:secret@example.com/", "ftp://example.com/"],
    )
    def test_invalid_url_makes_no_request(self, url):
        fetcher = FakeFetcher(HttpResponse(200, "OK", None))
        with pytest.raises(InvalidInputError, match=r"^Invalid URL"):
            make(fetcher=fetcher).http_check(url)
        assert fetcher.calls == []

    @pytest.mark.parametrize(
        "url",
        [
            "http://127.0.0.1:8080/",
            "http://169.254.169.254/latest/meta-data/",
            "http://intranet.example/",
            "http://[::1]/",
        ],
    )
    def test_non_public_destination_makes_no_request(self, url):
        fetcher = FakeFetcher(HttpResponse(200, "OK", None))
        with pytest.raises(BlockedDestinationError, match="NETDIAG_ALLOW_PRIVATE"):
            make(fetcher=fetcher).http_check(url)
        assert fetcher.calls == []

    @pytest.mark.parametrize("timeout", [0, 11, 60])
    def test_timeout_out_of_bounds(self, timeout):
        fetcher = FakeFetcher(HttpResponse(200, "OK", None))
        with pytest.raises(InvalidInputError):
            make(fetcher=fetcher).http_check("https://example.com/", timeout_seconds=timeout)
        assert fetcher.calls == []
