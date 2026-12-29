"""Hypothesis property tests for TOTP, recovery-code, and WebAuthn domain invariants.

Notes/Architectural Intent:
    Covers RFC 6238 TOTP replay monotonicity, recovery-code normalization
    idempotence, base64url round-trips, and construction invariants for
    ``WebAuthnCredential`` and ``PasskeyChallenge``.
"""

from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from hexastack_auth.adapters.mfa_memory import InMemoryTotpRepository
from hexastack_auth.adapters.totp import (
    PyOtpAdapter,
    StdlibTotpAdapter,
    _normalize_recovery_code,
)
from hexastack_auth.adapters.webauthn import _b64url_decode, _b64url_encode
from hexastack_auth.domain.exceptions import MfaReplayError
from hexastack_auth.domain.mfa import (
    MfaRecoveryCode,
    PasskeyChallenge,
    WebAuthnCredential,
)

_TOTP = StdlibTotpAdapter()
_BASE32_SECRET = st.binary(min_size=10, max_size=32).map(
    lambda raw: base64.b32encode(raw).decode("ascii").rstrip("=")
)
_EPOCH_SECONDS = st.integers(min_value=1_700_000_000, max_value=2_000_000_000)


@given(secret=_BASE32_SECRET, ts=_EPOCH_SECONDS, period=st.sampled_from([15, 30, 60]))
@settings(max_examples=60, deadline=None)
def test_totp_verify_accepts_current_and_rejects_replay(
    secret: str,
    ts: int,
    period: int,
) -> None:
    """Verify a valid TOTP code succeeds once and is rejected on replay.

    Args:
        secret: Generated Base32 TOTP secret.
        ts: Unix timestamp in seconds.
        period: TOTP time-step duration in seconds.

    Returns:
        None.

    Notes/Architectural Intent:
        Enforces RFC 6238 §5.2 replay resistance and monotonic step progression.
    """
    now = datetime.fromtimestamp(ts, tz=UTC)
    code = _TOTP.generate_code(secret=secret, period=period, now=now)
    matched_step = _TOTP.verify_code(
        secret=secret,
        code=code,
        period=period,
        now=now,
    )
    expected_step = ts // period
    step_ok = matched_step == expected_step
    assert step_ok is True

    with pytest.raises(MfaReplayError):
        _TOTP.verify_code(
            secret=secret,
            code=code,
            period=period,
            last_used_step=matched_step,
            now=now,
        )


@given(secret=_BASE32_SECRET, ts=_EPOCH_SECONDS)
@settings(max_examples=40, deadline=None)
def test_totp_window_accepts_adjacent_step_without_replay(
    secret: str,
    ts: int,
) -> None:
    """Verify codes from the next step are accepted when advancing past last_used_step.

    Args:
        secret: Generated Base32 TOTP secret.
        ts: Unix timestamp in seconds.

    Returns:
        None.

    Notes/Architectural Intent:
        Validates strict monotonicity across clock-skew windows.
    """
    t0 = datetime.fromtimestamp(ts, tz=UTC)
    t1 = datetime.fromtimestamp(ts + 30, tz=UTC)
    step0 = ts // 30
    next_code = _TOTP.generate_code(secret=secret, now=t1)
    matched_step = _TOTP.verify_code(
        secret=secret,
        code=next_code,
        valid_window=1,
        last_used_step=step0,
        now=t0,
    )
    advanced = matched_step > step0
    assert advanced is True


@given(raw=st.text(max_size=64))
@settings(max_examples=75, deadline=None)
def test_recovery_code_normalization_idempotent_and_canonical(raw: str) -> None:
    """Verify recovery-code normalization is idempotent and strips separators.

    Args:
        raw: Arbitrary candidate recovery code string.

    Returns:
        None.

    Notes/Architectural Intent:
        Guarantees formatting variations (spaces, hyphens, lowercase) collapse
        to the exact same canonical representation.
    """
    once = _normalize_recovery_code(raw)
    twice = _normalize_recovery_code(once)
    idem_ok = once == twice
    no_hyphen = "-" not in once
    no_space = " " not in once
    is_upper = once == once.upper()
    assert idem_ok is True
    assert no_hyphen is True
    assert no_space is True
    assert is_upper is True


@given(raw=st.binary(min_size=0, max_size=128))
@settings(max_examples=75, deadline=None)
def test_b64url_roundtrip(raw: bytes) -> None:
    """Verify WebAuthn base64url encode/decode round-trips arbitrary byte buffers.

    Args:
        raw: Arbitrary byte buffer representing credential IDs or challenges.

    Returns:
        None.

    Notes/Architectural Intent:
        Ensures unpadded base64url wire encoding never drops or corrupts bytes.
    """
    encoded = _b64url_encode(raw)
    decoded = _b64url_decode(encoded)
    roundtrip_ok = decoded == raw
    no_padding = "=" not in encoded
    assert roundtrip_ok is True
    assert no_padding is True


@given(
    cred_id=st.text(min_size=1, max_size=40).filter(lambda s: bool(s.strip())),
    user_id=st.text(min_size=1, max_size=40).filter(lambda s: bool(s.strip())),
    sign_count=st.integers(min_value=-10, max_value=10_000),
    public_key=st.binary(min_size=1, max_size=64),
)
@settings(max_examples=60, deadline=None)
def test_webauthn_credential_sign_count_invariant(
    cred_id: str,
    user_id: str,
    sign_count: int,
    public_key: bytes,
) -> None:
    """Verify WebAuthnCredential rejects negative sign_count and accepts non-negative.

    Args:
        cred_id: Non-empty credential identifier.
        user_id: Non-empty user identifier.
        sign_count: Candidate authenticator signature counter.
        public_key: Non-empty public key bytes.

    Returns:
        None.

    Notes/Architectural Intent:
        Preserves clone-detection counter invariants at aggregate construction time.
    """
    if sign_count < 0:
        with pytest.raises(ValueError, match="sign_count"):
            _ = WebAuthnCredential(
                credential_id=cred_id,
                user_id=user_id,
                public_key=public_key,
                sign_count=sign_count,
            )
    else:
        cred = WebAuthnCredential(
            credential_id=cred_id,
            user_id=user_id,
            public_key=public_key,
            sign_count=sign_count,
        )
        count_ok = cred.sign_count == sign_count
        assert count_ok is True


@given(
    challenge=st.text(min_size=1, max_size=40).filter(lambda s: bool(s.strip())),
    delta_seconds=st.integers(min_value=-3600, max_value=3600),
)
@settings(max_examples=50, deadline=None)
def test_passkey_challenge_expiration_monotonicity(
    challenge: str,
    delta_seconds: int,
) -> None:
    """Verify PasskeyChallenge.is_expired transitions cleanly at expires_at.

    Args:
        challenge: Non-empty challenge token string.
        delta_seconds: Offset relative to ``expires_at`` in seconds.

    Returns:
        None.

    Notes/Architectural Intent:
        Confirms expiry checks use inclusive ``now >= expires_at`` semantics.
    """
    expires_at = datetime(2026, 12, 28, 12, 0, 0, tzinfo=UTC)
    record = PasskeyChallenge(
        challenge=challenge,
        purpose="authentication",
        rp_id="example.com",
        expires_at=expires_at,
    )
    now = expires_at + timedelta(seconds=delta_seconds)
    expired = record.is_expired(now=now)
    expected = delta_seconds >= 0
    assert expired is expected


@given(
    secret=_BASE32_SECRET,
    ts=_EPOCH_SECONDS,
    period=st.sampled_from([15, 30, 60]),
    valid_window=st.integers(min_value=0, max_value=3),
)
@settings(max_examples=40, deadline=None)
def test_stdlib_and_pyotp_adapters_agree(
    secret: str,
    ts: int,
    period: int,
    valid_window: int,
) -> None:
    """Verify StdlibTotpAdapter and PyOtpAdapter produce and verify identical codes.

    Args:
        secret: Generated Base32 TOTP secret.
        ts: Unix timestamp in seconds.
        period: TOTP time-step duration in seconds.
        valid_window: Clock-skew step window.

    Returns:
        None.

    Notes/Architectural Intent:
        Differential oracle test ensuring both RFC 6238 adapters are strictly
        interchangeable across timestamps, intervals, and drift windows.
    """
    pyotp_adapter = PyOtpAdapter()
    now = datetime.fromtimestamp(ts, tz=UTC)
    stdlib_code = _TOTP.generate_code(secret=secret, period=period, now=now)
    pyotp_code = pyotp_adapter.generate_code(secret=secret, period=period, now=now)
    codes_match = stdlib_code == pyotp_code
    assert codes_match is True

    step_stdlib = _TOTP.verify_code(
        secret=secret,
        code=pyotp_code,
        valid_window=valid_window,
        period=period,
        now=now,
    )
    step_pyotp = pyotp_adapter.verify_code(
        secret=secret,
        code=stdlib_code,
        valid_window=valid_window,
        period=period,
        now=now,
    )
    steps_match = step_stdlib == step_pyotp
    assert steps_match is True


@given(
    code_hashes=st.lists(
        st.text(min_size=8, max_size=32).filter(lambda s: bool(s.strip())),
        min_size=1,
        max_size=10,
        unique=True,
    ),
    target_idx=st.integers(min_value=0, max_value=9),
)
@settings(max_examples=40, deadline=None)
def test_recovery_code_single_use_consumption(
    code_hashes: list[str],
    target_idx: int,
) -> None:
    """Verify consuming a recovery code succeeds once and invalidates duplicates.

    Args:
        code_hashes: Distinct hashed recovery codes.
        target_idx: Index selector wrapped modulo ``len(code_hashes)``.

    Returns:
        None.

    Notes/Architectural Intent:
        Enforces single-use recovery-code semantics at the repository boundary.
    """
    repo = InMemoryTotpRepository()
    records = [MfaRecoveryCode(user_id="alice", code_hash=h) for h in code_hashes]
    repo.save_recovery_codes("alice", records)
    chosen = code_hashes[target_idx % len(code_hashes)]

    first = repo.mark_recovery_code_used("alice", chosen)
    second = repo.mark_recovery_code_used("alice", chosen)
    assert first is True
    assert second is False
