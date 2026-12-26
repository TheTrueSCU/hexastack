"""Unit tests for hexastack_auth.domain.mfa models and invariants."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from hexastack_auth.domain.exceptions import (
    ChallengeExpiredError,
    CloneDetectedError,
    CredentialNotFoundError,
    InvalidMfaCodeError,
    MfaReplayError,
    PasskeyError,
)
from hexastack_auth.domain.mfa import (
    MfaRecoveryCode,
    PasskeyChallenge,
    TotpEnrollment,
    WebAuthnCredential,
)


class TestWebAuthnCredential:
    def test_valid_credential(self) -> None:
        cred = WebAuthnCredential(
            credential_id="cred-123",
            user_id="user-1",
            public_key=b"\x01\x02\x03",
            sign_count=5,
            transports=("internal", "hybrid"),
            aaguid="00000000-0000-0000-0000-000000000000",
            label="Laptop Touch ID",
        )
        assert cred.credential_id == "cred-123"
        assert cred.discoverable is True
        assert cred.last_used_at is None

    @pytest.mark.parametrize(
        ("credential_id", "user_id", "public_key", "sign_count", "match"),
        [
            ("  ", "u", b"x", 0, "credential_id"),
            ("c", "", b"x", 0, "user_id"),
            ("c", "u", b"", 0, "public_key"),
            ("c", "u", b"x", -1, "sign_count"),
        ],
    )
    def test_invalid_credential_rejected(
        self,
        credential_id: str,
        user_id: str,
        public_key: bytes,
        sign_count: int,
        match: str,
    ) -> None:
        with pytest.raises(ValueError, match=match):
            WebAuthnCredential(
                credential_id=credential_id,
                user_id=user_id,
                public_key=public_key,
                sign_count=sign_count,
            )


class TestPasskeyChallenge:
    def test_expiry_check_injectable_clock(self) -> None:
        now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        ch = PasskeyChallenge(
            challenge="abc123",
            purpose="registration",
            rp_id="example.com",
            expires_at=now + timedelta(minutes=5),
            user_id="u1",
        )
        assert ch.is_expired(now=now) is False
        assert ch.is_expired(now=now + timedelta(minutes=5)) is True

    def test_empty_fields_rejected(self) -> None:
        exp = datetime.now(UTC) + timedelta(minutes=1)
        with pytest.raises(ValueError, match="challenge"):
            PasskeyChallenge(
                challenge="",
                purpose="authentication",
                rp_id="example.com",
                expires_at=exp,
            )
        with pytest.raises(ValueError, match="rp_id"):
            PasskeyChallenge(
                challenge="x", purpose="authentication", rp_id=" ", expires_at=exp
            )


class TestTotpEnrollmentAndRecoveryCode:
    def test_valid_enrollment_and_recovery(self) -> None:
        enr = TotpEnrollment(
            user_id="u1",
            secret="JBSWY3DPEHPK3PXP",  # pragma: allowlist secret
            issuer="Hexastack",
            account_name="alice@example.com",
        )
        assert enr.digits == 6
        assert enr.period == 30
        assert enr.enabled is False

        rec = MfaRecoveryCode(user_id="u1", code_hash="hash1")
        assert rec.is_used is False
        used = MfaRecoveryCode(
            user_id="u1", code_hash="hash1", used_at=datetime.now(UTC)
        )
        assert used.is_used is True

    def test_invalid_enrollment_rejected(self) -> None:
        with pytest.raises(ValueError, match="user_id"):
            TotpEnrollment(user_id="", secret="ABC", issuer="App", account_name="a")
        with pytest.raises(ValueError, match="secret"):
            TotpEnrollment(user_id="u", secret=" ", issuer="App", account_name="a")
        with pytest.raises(ValueError, match="digits"):
            TotpEnrollment(
                user_id="u", secret="ABC", issuer="App", account_name="a", digits=7
            )
        with pytest.raises(ValueError, match="period"):
            TotpEnrollment(
                user_id="u", secret="ABC", issuer="App", account_name="a", period=0
            )

    def test_mfa_exception_hierarchy(self) -> None:
        assert issubclass(ChallengeExpiredError, PasskeyError)
        assert issubclass(CloneDetectedError, PasskeyError)
        assert issubclass(InvalidMfaCodeError, Exception)
        assert issubclass(MfaReplayError, Exception)
        err = CredentialNotFoundError("cred-9")
        assert err.credential_id == "cred-9"
        assert "cred-9" in str(err)
