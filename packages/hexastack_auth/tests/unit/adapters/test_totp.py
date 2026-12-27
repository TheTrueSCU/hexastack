"""Unit tests for RFC 6238 StdlibTotpAdapter and optional PyOtpAdapter."""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from hexastack_auth.adapters.totp import PyOtpAdapter, StdlibTotpAdapter
from hexastack_auth.domain.exceptions import InvalidMfaCodeError, MfaReplayError


class TestStdlibTotpAdapter:
    def test_generate_secret_and_uri(self) -> None:
        adapter = StdlibTotpAdapter()
        secret = adapter.generate_secret()
        assert len(secret) == 32
        assert "=" not in secret

        with pytest.raises(ValueError, match="at least 10 bytes"):
            adapter.generate_secret(8)

        uri = adapter.provisioning_uri(
            secret=secret,
            account_name="alice@example.com",
            issuer="Hexastack",
        )
        assert uri.startswith("otpauth://totp/Hexastack:alice%40example.com?")
        assert f"secret={secret}" in uri
        assert "issuer=Hexastack" in uri

    def test_rfc6238_test_vector_sha1(self) -> None:
        # RFC 6238 Appendix B: secret "12345678901234567890" (Base32: GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ)
        adapter = StdlibTotpAdapter()
        secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # pragma: allowlist secret
        ts = datetime.fromtimestamp(59, tz=UTC)
        code = adapter.generate_code(
            secret=secret, digits=8, period=30, algorithm="SHA1", now=ts
        )
        assert code == "94287082"

    def test_verify_code_window_and_replay_protection(self) -> None:
        adapter = StdlibTotpAdapter()
        secret = adapter.generate_secret()
        base = datetime(2026, 6, 1, 12, 0, 10, tzinfo=UTC)
        code = adapter.generate_code(secret=secret, now=base)

        step = adapter.verify_code(secret=secret, code=code, now=base)
        assert step == int(base.timestamp()) // 30

        # Within +/- 1 step skew
        skewed = base + timedelta(seconds=30)
        assert (
            adapter.verify_code(secret=secret, code=code, now=skewed, valid_window=1)
            == step
        )

        # Outside window fails
        with pytest.raises(InvalidMfaCodeError):
            adapter.verify_code(
                secret=secret,
                code=code,
                now=base + timedelta(seconds=120),
                valid_window=1,
            )

        # Replay of same step fails
        with pytest.raises(MfaReplayError):
            adapter.verify_code(secret=secret, code=code, now=base, last_used_step=step)

        # Malformed code fails
        with pytest.raises(InvalidMfaCodeError):
            adapter.verify_code(secret=secret, code="abc", now=base)

        # Invalid Base32 secret fails
        with pytest.raises(InvalidMfaCodeError):
            adapter.generate_code(secret="!!!", now=base)

    def test_recovery_codes_roundtrip(self) -> None:
        adapter = StdlibTotpAdapter()
        codes = adapter.generate_recovery_codes(count=4)
        assert len(codes) == 4
        assert "-" in codes[0]

        digest = adapter.hash_recovery_code(codes[0])
        # Case/hyphen insensitive verification
        assert adapter.verify_recovery_code(codes[0], digest) is True
        assert (
            adapter.verify_recovery_code(codes[0].replace("-", "").lower(), digest)
            is True
        )
        assert adapter.verify_recovery_code("ZZZZ-ZZZZ", digest) is False
        assert adapter.verify_recovery_code("", digest) is False
        assert adapter.verify_recovery_code(codes[0], "malformed-hash") is False


class TestPyOtpAdapter:
    def test_delegates_to_pyotp(self) -> None:
        fake_totp = SimpleNamespace(
            provisioning_uri=lambda name, issuer_name: (
                f"otpauth://totp/{issuer_name}:{name}?secret=FAKE"
            )
        )
        fake_pyotp = SimpleNamespace(
            random_base32=lambda length: "A" * length,
            TOTP=lambda secret, digits, interval, digest: fake_totp,
        )
        with patch.dict(sys.modules, {"pyotp": fake_pyotp}):
            adapter = PyOtpAdapter()
            secret = adapter.generate_secret()
            assert secret == "A" * 32
            uri = adapter.provisioning_uri(
                secret=secret,
                account_name="bob@example.com",
                issuer="Hexastack",
            )
            assert uri == "otpauth://totp/Hexastack:bob@example.com?secret=FAKE"
