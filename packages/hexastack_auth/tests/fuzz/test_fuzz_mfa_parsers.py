"""Atheris coverage-guided and adversarial fuzz harness for MFA/Passkey parsers.

Notes/Architectural Intent:
    Stress tests Base32 TOTP secret decoding, base64url WebAuthn ID decoding,
    OTP/recovery-code normalization, ``otpauth://`` URI formatting, and JSON
    credential dict parsing prior to ``py_webauthn`` verification.
"""

from __future__ import annotations

import binascii
import contextlib
import json
import random
import sys
import time
from datetime import UTC, datetime
from typing import Any

from hexastack_auth.adapters.totp import (
    StdlibTotpAdapter,
    _decode_base32_secret,
    _normalize_recovery_code,
)
from hexastack_auth.adapters.webauthn import _b64url_decode, _b64url_encode
from hexastack_auth.domain.exceptions import InvalidMfaCodeError, MfaReplayError
from hexastack_auth.domain.mfa import (
    MfaRecoveryCode,
    PasskeyChallenge,
    TotpEnrollment,
    WebAuthnCredential,
)

try:
    import atheris  # type: ignore[import-not-found]
except ImportError:
    atheris = None  # type: ignore[assignment]

_MAX_PER_CALL_DURATION = 0.25
_MAX_INPUT_BYTES = 8_192
_TOTP = StdlibTotpAdapter()
_FIXED_NOW = datetime(2026, 12, 28, 0, 0, 0, tzinfo=UTC)


def fuzz_one_input(data: bytes) -> None:
    """Execute one fuzzed byte sequence against MFA and Passkey input parsers.

    Args:
        data: Arbitrary byte sequence from libFuzzer or standalone generator.

    Raises:
        AssertionError: If a parser raises an unexpected exception or violates an invariant.
        TimeoutError: If processing exceeds the per-call latency budget.

    Notes/Architectural Intent:
        Avoids invoking expensive PBKDF2 hashing inside the hot loop so libFuzzer
        achieves high executions per second across parser branches.
    """
    if not data or len(data) > _MAX_INPUT_BYTES:
        return

    t0 = time.perf_counter()
    text = data.decode("utf-8", errors="ignore")

    # 1. Base32 TOTP secret decoding
    try:
        secret_bytes = _decode_base32_secret(text)
    except InvalidMfaCodeError:
        secret_bytes = None
    except Exception as exc:
        raise AssertionError(
            f"Unexpected exception in _decode_base32_secret: {type(exc).__name__}: {exc}"
        ) from exc

    if secret_bytes is not None:
        is_bytes = isinstance(secret_bytes, bytes)
        assert is_bytes is True

    # 2. Recovery-code normalization idempotence
    norm1 = _normalize_recovery_code(text)
    norm2 = _normalize_recovery_code(norm1)
    idem_ok = norm1 == norm2
    assert idem_ok is True

    # 3. TOTP code verification parser (format & Base32 validation)
    with contextlib.suppress(InvalidMfaCodeError, MfaReplayError):
        step = _TOTP.verify_code(
            secret=text,
            code=text[:8],
            now=_FIXED_NOW,
        )
        step_ok = step >= 0
        assert step_ok is True

    # 4. otpauth:// provisioning URI formatting
    uri = _TOTP.provisioning_uri(
        secret=text[:64],
        account_name=text[:64],
        issuer=text[:32],
    )
    uri_ok = uri.startswith("otpauth://totp/")
    assert uri_ok is True

    # 5. WebAuthn base64url encode/decode round-trip and adversarial decode
    encoded_id = _b64url_encode(data[:64])
    decoded_id = _b64url_decode(encoded_id)
    b64_ok = decoded_id == data[:64]
    assert b64_ok is True

    with contextlib.suppress(binascii.Error, ValueError, UnicodeEncodeError):
        raw_decoded = _b64url_decode(text[:128])
        raw_ok = isinstance(raw_decoded, bytes)
        assert raw_ok is True

    # 6. Pre-py_webauthn JSON credential dict & domain model construction
    with contextlib.suppress(json.JSONDecodeError, ValueError, TypeError):
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            cred_id = str(parsed.get("id", ""))
            user_id = str(parsed.get("user_id", ""))
            challenge = str(parsed.get("challenge", ""))
            rp_id = str(parsed.get("rp_id", "localhost"))
            if cred_id.strip():
                with contextlib.suppress(ValueError):
                    _ = WebAuthnCredential(
                        credential_id=cred_id,
                        user_id=user_id,
                        public_key=data[:32] or b"\x01",
                    )
            if challenge.strip():
                with contextlib.suppress(ValueError):
                    _ = PasskeyChallenge(
                        challenge=challenge,
                        purpose="authentication",
                        rp_id=rp_id,
                        expires_at=_FIXED_NOW,
                    )
            with contextlib.suppress(ValueError):
                _ = TotpEnrollment(
                    user_id=user_id,
                    secret=text[:32],
                    issuer="Hexastack",
                    account_name=user_id or "user",
                )
            _ = MfaRecoveryCode(user_id=user_id, code_hash=norm1)

    elapsed = time.perf_counter() - t0
    if elapsed > _MAX_PER_CALL_DURATION:
        raise TimeoutError(
            f"MFA parser fuzzing took {elapsed:.4f}s (> {_MAX_PER_CALL_DURATION}s)"
        )


def test_fuzz_mfa_parsers_smoke() -> None:
    """Smoke test MFA/Passkey parser fuzz harness under pytest.

    Returns:
        None.

    Notes/Architectural Intent:
        Verifies the standalone corpus completes cleanly in PR CI without
        requiring native libFuzzer.
    """
    res = run_standalone(runs=25)
    passed = res["passed"]
    assert passed is True


def run_standalone(runs: int = 100) -> dict[str, Any]:
    """Execute standalone fuzzing loop without requiring native libFuzzer.

    Args:
        runs: Number of synthetic inputs to execute.

    Returns:
        Summary dictionary with run count, pass flag, and elapsed duration.

    Notes/Architectural Intent:
        Covers Base32 secrets, hyphenated recovery codes, malformed base64url
        strings, JSON credential dicts, and raw arbitrary bytes.
    """
    start = time.perf_counter()
    passed = 0
    rng = random.Random(42)  # noqa: S311

    for i in range(runs):
        choice = i % 5
        if choice == 0:
            payload = _TOTP.generate_secret().encode("ascii")
        elif choice == 1:
            payload = f"ab cd-{i:04d}-efgh".encode()
        elif choice == 2:
            payload = json.dumps(
                {
                    "id": f"cred_{i}",
                    "user_id": f"usr_{i}",
                    "challenge": f"chal_{i}",
                    "rp_id": "example.com",
                    "rawId": "not!valid@base64url",
                }
            ).encode("utf-8")
        elif choice == 3:
            payload = b"otpauth://totp/Issuer:user@example.com?secret=JBSWY3DPEHPK3PXP"
        else:
            payload = bytes(rng.getrandbits(8) for _ in range(rng.randint(1, 96)))

        fuzz_one_input(payload)
        passed += 1

    duration = time.perf_counter() - start
    return {
        "runs": runs,
        "passed": passed == runs,
        "duration_seconds": duration,
    }


def main() -> None:
    """Entry point for native Atheris or standalone execution.

    Returns:
        None.

    Notes/Architectural Intent:
        Delegates to libFuzzer when Atheris is installed and invoked with corpus
        arguments; otherwise runs the deterministic standalone loop.
    """
    if atheris is not None and len(sys.argv) > 1 and sys.argv[1] != "--standalone":
        atheris.Setup(sys.argv, fuzz_one_input)
        atheris.Fuzz()
    else:
        runs = 1000
        print(f"Running standalone MFA parser fuzzer ({runs} runs)...")  # noqa: T201
        res = run_standalone(runs)
        print(  # noqa: T201
            f"Completed {res['runs']} runs in {res['duration_seconds']:.2f}s (passed: {res['passed']})"
        )


if __name__ == "__main__":
    main()
