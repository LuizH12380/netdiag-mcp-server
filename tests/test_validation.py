import pytest

from netdiag_mcp_server.errors import InvalidInputError
from netdiag_mcp_server.validation import (
    MAX_COUNT,
    MAX_TIMEOUT_SECONDS,
    validate_count,
    validate_host,
    validate_timeout,
    validate_url,
)


class TestValidateHost:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("example.com", "example.com"),
            ("Example.COM", "example.com"),
            ("example.com.", "example.com"),
            ("dns.google", "dns.google"),
            ("localhost", "localhost"),
            ("xn--bcher-kva.example", "xn--bcher-kva.example"),
            ("8.8.8.8", "8.8.8.8"),
            ("2001:4860:4860::8888", "2001:4860:4860::8888"),
            ("2001:4860:4860:0::8888", "2001:4860:4860::8888"),
            ("  example.com  ", "example.com"),
        ],
    )
    def test_accepts_hostnames_and_ip_literals(self, raw, expected):
        assert validate_host(raw) == expected

    @pytest.mark.parametrize(
        "raw",
        [
            "",
            "   ",
            "example.com; rm -rf ~",
            "example.com && id",
            "$(whoami).example.com",
            "`id`",
            "-f",
            "-c 100 example.com",
            "exa mple.com",
            "example..com",
            "-example.com",
            "example-.com",
            "exa_mple.com",
            "example.com/path",
            "http://example.com",
            "exämple.com",
            "fe80::1%eth0",
            "a" * 64 + ".com",
            ".".join(["a" * 50] * 6),
            "example.com\n",
            "example.com\x00",
        ],
    )
    def test_rejects_invalid_or_dangerous_hosts(self, raw):
        with pytest.raises(InvalidInputError) as exc:
            validate_host(raw)
        message = str(exc.value)
        assert message.startswith("Invalid host")
        assert "example.com" in message

    def test_rejects_non_string(self):
        with pytest.raises(InvalidInputError):
            validate_host(123)  # type: ignore[arg-type]


class TestValidateUrl:
    def test_accepts_https_url(self):
        result = validate_url("https://Example.com/status?x=1")
        assert result.url == "https://Example.com/status?x=1"
        assert result.host == "example.com"
        assert result.scheme == "https"
        assert result.port is None

    def test_accepts_http_url_with_port_and_ipv6(self):
        result = validate_url("http://[2001:4860:4860::8888]:8080/")
        assert result.host == "2001:4860:4860::8888"
        assert result.port == 8080
        assert result.scheme == "http"

    @pytest.mark.parametrize(
        ("raw", "fragment"),
        [
            ("file:///etc/passwd", "http"),
            ("ftp://example.com/", "http"),
            ("gopher://example.com/", "http"),
            ("example.com", "http"),
            ("https://", "host"),
            ("https://user:secret@example.com/", "credentials"),
            ("https://user@example.com/", "credentials"),
            ("https://exa mple.com/", ""),
            ("https://example.com:99999/", "port"),
            ("https://example.com/\nX-Injected: 1", ""),
            ("https://-bad.example.com/", ""),
            ("https://example.com/" + "a" * 2100, "2048"),
        ],
    )
    def test_rejects_invalid_urls(self, raw, fragment):
        with pytest.raises(InvalidInputError) as exc:
            validate_url(raw)
        message = str(exc.value)
        assert message.startswith("Invalid URL")
        assert fragment in message
        assert "https://example.com" in message


class TestLimits:
    @pytest.mark.parametrize("value", [1, 4, MAX_COUNT])
    def test_count_within_bounds(self, value):
        assert validate_count(value) == value

    @pytest.mark.parametrize("value", [0, -1, MAX_COUNT + 1, 1000, True, 2.5, "3", None])
    def test_count_out_of_bounds_or_wrong_type(self, value):
        with pytest.raises(InvalidInputError, match="between 1 and 10"):
            validate_count(value)

    @pytest.mark.parametrize("value", [1, 2.5, MAX_TIMEOUT_SECONDS])
    def test_timeout_within_bounds(self, value):
        assert validate_timeout(value) == float(value)

    @pytest.mark.parametrize("value", [0, 0.5, MAX_TIMEOUT_SECONDS + 1, -3, True, "5", None])
    def test_timeout_out_of_bounds_or_wrong_type(self, value):
        with pytest.raises(InvalidInputError, match="between 1 and 10"):
            validate_timeout(value)
