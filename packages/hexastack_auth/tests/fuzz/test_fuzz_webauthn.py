"""Atheris coverage-guided and adversarial fuzz harness for PyWebAuthnAdapter.

Notes/Architectural Intent:
    Stress tests ``PyWebAuthnAdapter.verify_registration`` and
    ``PyWebAuthnAdapter.verify_authentication`` with malformed CBOR, base64url,
    attestation objects, and arbitrary JSON credential payloads to guarantee
    fail-closed ``PasskeyError`` / ``CloneDetectedError`` behavior without
    unhandled crashes.
"""

from __future__ import annotations

import contextlib
import json
import random
import sys
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from hexastack_auth.adapters.webauthn import PyWebAuthnAdapter, _b64url_encode
from hexastack_auth.domain.exceptions import (
    ChallengeExpiredError,
    CloneDetectedError,
    PasskeyError,
)
from hexastack_auth.domain.mfa import PasskeyChallenge, WebAuthnCredential
from hexastack_core.utils.imports import optional_dependency

atheris = optional_dependency("atheris")

_MAX_PER_CALL_DURATION = 0.5
_MAX_INPUT_BYTES = 16_384
_ADAPTER = PyWebAuthnAdapter(
    rp_id="example.com",
    rp_name="Hexastack",
    origin="https://example.com",
)
_REG_CHALLENGE = PasskeyChallenge(
    challenge=_b64url_encode(b"0123456789abcdef0123456789abcdef"),
    purpose="registration",
    rp_id="example.com",
    user_id="fuzz-user",
    expires_at=datetime.now(UTC) + timedelta(hours=1),
)
_AUTH_CHALLENGE = PasskeyChallenge(
    challenge=_b64url_encode(b"fedcba9876543210fedcba9876543210"),
    purpose="authentication",
    rp_id="example.com",
    user_id="fuzz-user",
    expires_at=datetime.now(UTC) + timedelta(hours=1),
)
_STORED_CRED = WebAuthnCredential(
    credential_id=_b64url_encode(b"fuzz-credential-id"),
    user_id="fuzz-user",
    public_key=b"\xa5\x01\x02\x03\x26\x20\x01\x21X fuzz",
    sign_count=1,
)


def _build_candidate_credentials(data: bytes) -> list[dict[str, Any]]:
    """Build malformed WebAuthn credential dicts derived from fuzzed bytes.

    Args:
        data: Arbitrary fuzz input bytes.

    Returns:
        List of candidate credential dictionaries to feed to the adapter.

    Notes/Architectural Intent:
        Combines raw JSON decoding with structured envelopes carrying fuzzed
        base64url fields so deeper ``py_webauthn`` CBOR/ASN.1 parser branches
        are reached frequently.
    """
    b64_payload = _b64url_encode(data)
    candidates: list[dict[str, Any]] = [
        {
            "id": b64_payload[:64],
            "rawId": b64_payload[:64],
            "type": "public-key",
            "response": {
                "clientDataJSON": b64_payload,
                "attestationObject": b64_payload,
                "authenticatorData": b64_payload,
                "signature": b64_payload,
            },
        }
    ]
    with contextlib.suppress(UnicodeDecodeError, json.JSONDecodeError, ValueError):
        parsed = json.loads(data.decode("utf-8"))
        if isinstance(parsed, dict):
            candidates.append(parsed)
    return candidates


def fuzz_one_input(data: bytes) -> None:
    """Execute one fuzzed byte sequence against PyWebAuthnAdapter verifiers.

    Args:
        data: Arbitrary byte sequence from libFuzzer or standalone generator.

    Raises:
        AssertionError: If either verifier raises an unexpected exception type.
        TimeoutError: If processing exceeds the per-call latency budget.

    Notes/Architectural Intent:
        Only domain-mapped ``PasskeyError``, ``ChallengeExpiredError``, and
        ``CloneDetectedError`` are accepted as safe fail-closed rejections.
    """
    if not data or len(data) > _MAX_INPUT_BYTES:
        return

    t0 = time.perf_counter()
    for candidate in _build_candidate_credentials(data):
        try:
            with contextlib.suppress(PasskeyError, ChallengeExpiredError):
                _ADAPTER.verify_registration(
                    credential=candidate,
                    challenge=_REG_CHALLENGE,
                )
        except Exception as exc:
            raise AssertionError(
                f"Unhandled exception in verify_registration: {type(exc).__name__}: {exc}"
            ) from exc

        try:
            with contextlib.suppress(
                PasskeyError, ChallengeExpiredError, CloneDetectedError
            ):
                _ADAPTER.verify_authentication(
                    credential=candidate,
                    challenge=_AUTH_CHALLENGE,
                    stored_credential=_STORED_CRED,
                )
        except Exception as exc:
            raise AssertionError(
                f"Unhandled exception in verify_authentication: {type(exc).__name__}: {exc}"
            ) from exc

    elapsed = time.perf_counter() - t0
    if elapsed > _MAX_PER_CALL_DURATION:
        raise TimeoutError(
            f"PyWebAuthnAdapter fuzz iteration exceeded {_MAX_PER_CALL_DURATION}s: {elapsed:.3f}s"
        )


def test_fuzz_webauthn_adversarial_corpus() -> None:
    """Run deterministic malformed payloads against PyWebAuthnAdapter.

    Notes/Architectural Intent:
        Provides fast CI regression coverage for malformed CBOR/base64/JSON
        WebAuthn payloads even when Atheris/libFuzzer is unavailable.
    """
    rng = random.Random(20261228)  # noqa: S311
    corpus: list[bytes] = [
        b"{}",
        b'{"id": null, "response": {}}',
        b'{"id": "abc", "type": "public-key", "response": {"attestationObject": "\xff"}}',
        b"\xa5\x01\x02\x03\x26",
        b"not-valid-cbor-or-json" * 10,
    ]
    corpus.extend(rng.randbytes(rng.randint(1, 512)) for _ in range(40))
    for sample in corpus:
        fuzz_one_input(sample)


def main() -> None:
    """Launch Atheris libFuzzer loop when executed directly.

    Raises:
        RuntimeError: If ``atheris`` is not installed in the current environment.
    """
    if atheris is None:
        raise RuntimeError(
            "atheris is required to run fuzzing directly (uv run --group fuzz ...)."
        )
    atheris.Setup(sys.argv, fuzz_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
