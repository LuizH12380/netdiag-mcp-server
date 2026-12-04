import pytest

from netdiag_mcp_server.errors import BlockedDestinationError
from netdiag_mcp_server.policy import (
    ALLOW_PRIVATE_ENV,
    allow_private_from_env,
    classify_address,
    ensure_destination_allowed,
)


@pytest.mark.parametrize(
    ("address", "category"),
    [
        ("8.8.8.8", None),
        ("1.1.1.1", None),
        ("2001:4860:4860::8888", None),
        ("127.0.0.1", "loopback"),
        ("::1", "loopback"),
        ("10.0.0.5", "private"),
        ("172.16.3.4", "private"),
        ("192.168.1.10", "private"),
        ("fd00::1", "private"),
        ("169.254.169.254", "link-local"),
        ("fe80::1", "link-local"),
        ("0.0.0.0", "unspecified"),
        ("::", "unspecified"),
        ("224.0.0.1", "multicast"),
        ("ff02::1", "multicast"),
        ("100.64.0.1", "non-public"),
        ("192.0.2.10", "non-public"),
        ("240.0.0.1", "reserved"),
        ("::ffff:127.0.0.1", "loopback"),
        ("::ffff:10.1.2.3", "private"),
        ("::ffff:8.8.8.8", None),
    ],
)
def test_classify_address(address, category):
    assert classify_address(address) == category


class TestEnsureDestinationAllowed:
    def test_public_addresses_are_allowed(self):
        ensure_destination_allowed("dns.google", ["8.8.8.8", "8.8.4.4"], allow_private=False)

    def test_private_address_is_blocked_with_actionable_message(self):
        with pytest.raises(BlockedDestinationError) as exc:
            ensure_destination_allowed("intranet.example", ["10.0.0.5"], allow_private=False)
        message = str(exc.value)
        assert "'intranet.example'" in message
        assert "10.0.0.5" in message
        assert "private" in message
        assert ALLOW_PRIVATE_ENV in message

    def test_mixed_answer_is_blocked(self):
        with pytest.raises(BlockedDestinationError, match=r"192\.168\.1\.10"):
            ensure_destination_allowed(
                "mixed.example", ["8.8.8.8", "192.168.1.10"], allow_private=False
            )

    def test_allow_private_disables_blocking(self):
        ensure_destination_allowed("router", ["192.168.1.1", "127.0.0.1"], allow_private=True)


class TestAllowPrivateFromEnv:
    @pytest.mark.parametrize("value", ["1", "true", "TRUE", "yes", "on", " On "])
    def test_truthy_values(self, value):
        assert allow_private_from_env({ALLOW_PRIVATE_ENV: value}) is True

    @pytest.mark.parametrize("value", ["", "0", "false", "no", "off", "talvez", "2"])
    def test_other_values_keep_blocking(self, value):
        assert allow_private_from_env({ALLOW_PRIVATE_ENV: value}) is False

    def test_missing_variable_keeps_blocking(self):
        assert allow_private_from_env({}) is False
