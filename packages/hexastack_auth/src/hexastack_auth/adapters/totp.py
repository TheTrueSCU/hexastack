"""RFC 6238 TOTP and single-use MFA recovery-code adapters.

Notes/Architectural Intent:
    ``StdlibTotpAdapter`` provides a zero-dependency pure-stdlib RFC 6238/4226
    implementation using ``hmac``, ``hashlib``, and constant-time comparisons.
    ``PyOtpAdapter`` wraps the optional ``pyotp`` library when preferred.
    Both support injectable ``PasswordHasherPort`` implementations (e.g., Argon2,
    bcrypt, PBKDF2) for recovery-code hashing.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from hexastack_auth.adapters.password import Pbkdf2PasswordHasher
from hexastack_auth.domain.exceptions import InvalidMfaCodeError, MfaReplayError
from hexastack_auth.domain.mfa import TotpAlgorithm
from hexastack_auth.ports.mfa import TotpPort
from hexastack_auth.ports.password import PasswordHasherPort
from hexastack_core.utils import require_dependency

_HASH_ALGORITHMS: dict[TotpAlgorithm, str] = {
    "SHA1": "sha1",
    "SHA256": "sha256",
    "SHA512": "sha512",
}

_RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # pragma: allowlist secret


def _normalize_recovery_code(code: str) -> str:
    return code.replace("-", "").replace(" ", "").strip().upper()


def _decode_base32_secret(secret: str) -> bytes:
    cleaned = secret.replace(" ", "").strip().upper()
    if not cleaned:
        raise InvalidMfaCodeError("TOTP secret cannot be empty.")
    padding = "=" * ((8 - len(cleaned) % 8) % 8)
    try:
        return base64.b32decode(cleaned + padding, casefold=True)
    except Exception as exc:
        raise InvalidMfaCodeError(f"Invalid Base32 TOTP secret: {exc}") from exc


def _compute_hotp(
    secret_bytes: bytes,
    counter: int,
    *,
    digits: int,
    algorithm: TotpAlgorithm,
) -> str:
    digest_name = _HASH_ALGORITHMS[algorithm]
    counter_bytes = struct.pack(">Q", counter)
    mac = hmac.new(secret_bytes, counter_bytes, digest_name).digest()
    offset = mac[-1] & 0x0F
    truncated = struct.unpack(">I", mac[offset : offset + 4])[0] & 0x7FFFFFFF
    otp = truncated % (10**digits)
    return f"{otp:0{digits}d}"


def _require_pyotp() -> Any:
    return require_dependency(
        "pyotp",
        extra="totp",
        package="hexastack-auth",
        feature_name="PyOtpAdapter",
    )


class StdlibTotpAdapter(TotpPort):
    """Pure-stdlib RFC 6238 TOTP and recovery-code adapter.

    Notes/Architectural Intent:
        Requires zero external dependencies beyond Python's standard library.
        Defaults to ``Pbkdf2PasswordHasher`` for recovery codes so stored hashes
        are salted and memory/CPU-hardened; callers may inject ``Argon2PasswordHasher``
        or ``BcryptPasswordHasher`` via ``recovery_hasher``.
    """

    def __init__(
        self,
        *,
        recovery_hasher: PasswordHasherPort | None = None,
    ) -> None:
        """Initialize the TOTP adapter.

        Args:
            recovery_hasher: Optional ``PasswordHasherPort`` for recovery codes.
                Defaults to ``Pbkdf2PasswordHasher(iterations=120_000)``.
        """
        self._recovery_hasher = recovery_hasher or Pbkdf2PasswordHasher(
            iterations=120_000
        )

    def generate_secret(self, nbytes: int = 20) -> str:
        """Generate an unpadded uppercase Base32 TOTP secret.

        Args:
            nbytes: CSPRNG entropy in bytes (default 20 = 160 bits).

        Returns:
            Unpadded Base32 secret string.

        Raises:
            ValueError: If ``nbytes`` is less than 10.
        """
        if nbytes < 10:
            msg = f"TOTP secret requires at least 10 bytes of entropy, got {nbytes}."
            raise ValueError(msg)
        raw = secrets.token_bytes(nbytes)
        return base64.b32encode(raw).decode("ascii").rstrip("=")

    def provisioning_uri(
        self,
        *,
        secret: str,
        account_name: str,
        issuer: str,
        digits: int = 6,
        period: int = 30,
        algorithm: TotpAlgorithm = "SHA1",
    ) -> str:
        """Build an ``otpauth://totp/...`` URI compatible with authenticator apps.

        Args:
            secret: Base32 shared secret.
            account_name: User identifier (e.g. email address).
            issuer: Service/application display name.
            digits: OTP digit length (6 or 8).
            period: Time-step seconds.
            algorithm: HMAC algorithm (``SHA1``, ``SHA256``, ``SHA512``).

        Returns:
            RFC-compliant ``otpauth://totp/`` URI.
        """
        label = f"{quote(issuer)}:{quote(account_name)}"
        cleaned_secret = secret.replace(" ", "").strip().upper()
        return (
            f"otpauth://totp/{label}"
            f"?secret={cleaned_secret}"
            f"&issuer={quote(issuer)}"
            f"&algorithm={algorithm}"
            f"&digits={digits}"
            f"&period={period}"
        )

    def generate_code(
        self,
        *,
        secret: str,
        digits: int = 6,
        period: int = 30,
        algorithm: TotpAlgorithm = "SHA1",
        now: datetime | None = None,
    ) -> str:
        """Compute the current RFC 6238 TOTP code (useful for tests and demos).

        Args:
            secret: Base32 shared secret.
            digits: OTP digit length (6 or 8).
            period: Time-step duration in seconds.
            algorithm: HMAC digest algorithm.
            now: Optional explicit UTC timestamp.

        Returns:
            Zero-padded decimal OTP code string.
        """
        ts = int((now or datetime.now(UTC)).timestamp())
        step = ts // period
        return _compute_hotp(
            _decode_base32_secret(secret),
            step,
            digits=digits,
            algorithm=algorithm,
        )

    def verify_code(
        self,
        *,
        secret: str,
        code: str,
        valid_window: int = 1,
        digits: int = 6,
        period: int = 30,
        algorithm: TotpAlgorithm = "SHA1",
        last_used_step: int | None = None,
        now: datetime | None = None,
    ) -> int:
        """Verify a candidate TOTP code with constant-time compare and replay defense.

        Args:
            secret: Base32 shared secret.
            code: Candidate decimal OTP code.
            valid_window: Allowed clock-skew steps on each side of current step.
            digits: Expected OTP digit count.
            period: Time-step duration in seconds.
            algorithm: HMAC algorithm.
            last_used_step: Last accepted time-step to reject replays.
            now: Optional explicit UTC timestamp.

        Returns:
            Matched integer time-step.

        Raises:
            InvalidMfaCodeError: If code syntax or HMAC digest does not match.
            MfaReplayError: If the matched time-step was already accepted.
        """
        candidate = code.strip().replace(" ", "")
        if len(candidate) != digits or not candidate.isdigit():
            raise InvalidMfaCodeError("Invalid TOTP code format.")

        secret_bytes = _decode_base32_secret(secret)
        ts = int((now or datetime.now(UTC)).timestamp())
        current_step = ts // period

        matched_step: int | None = None
        for delta in range(-abs(valid_window), abs(valid_window) + 1):
            step = current_step + delta
            if step < 0:
                continue
            expected = _compute_hotp(
                secret_bytes,
                step,
                digits=digits,
                algorithm=algorithm,
            )
            if hmac.compare_digest(candidate, expected):
                matched_step = step

        if matched_step is None:
            raise InvalidMfaCodeError("Invalid TOTP verification code.")
        if last_used_step is not None and matched_step <= last_used_step:
            raise MfaReplayError("TOTP code has already been used for this time-step.")
        return matched_step

    def generate_recovery_codes(self, count: int = 10) -> list[str]:
        """Generate human-readable single-use recovery codes (e.g. ``ABCD-EFGH``).

        Args:
            count: Number of codes to generate.

        Returns:
            List of plaintext recovery codes.
        """
        codes: list[str] = []
        for _ in range(count):
            left = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(4))
            right = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(4))
            codes.append(f"{left}-{right}")
        return codes

    def hash_recovery_code(self, code: str) -> str:
        """Hash a normalized recovery code using the configured ``PasswordHasherPort``.

        Args:
            code: Plaintext recovery code.

        Returns:
            Salted hash string safe for storage.
        """
        normalized = _normalize_recovery_code(code)
        return self._recovery_hasher.hash_password(normalized)

    def verify_recovery_code(self, code: str, code_hash: str) -> bool:
        """Verify a recovery code against its stored hash.

        Args:
            code: Candidate plaintext recovery code.
            code_hash: Stored hash string.

        Returns:
            True if the code matches the hash, False otherwise.
        """
        normalized = _normalize_recovery_code(code)
        if not normalized or not code_hash:
            return False
        try:
            return self._recovery_hasher.verify_password(normalized, code_hash)
        except Exception:
            return False


class PyOtpAdapter(StdlibTotpAdapter):
    """Optional ``pyotp``-backed TOTP adapter implementing ``TotpPort``.

    Notes/Architectural Intent:
        Delegates secret generation and ``otpauth://`` URI formatting to ``pyotp``
        while reusing ``StdlibTotpAdapter``'s replay-protected verification and
        salted recovery-code hashing.
    """

    def generate_secret(self, nbytes: int = 20) -> str:
        """Generate a Base32 TOTP secret via ``pyotp``.

        Args:
            nbytes: Entropy length (mapped to Base32 length >= 32 chars).

        Returns:
            Base32 shared secret.
        """
        pyotp = _require_pyotp()
        length = max(32, (nbytes * 8 + 4) // 5)
        return str(pyotp.random_base32(length=length))

    def provisioning_uri(
        self,
        *,
        secret: str,
        account_name: str,
        issuer: str,
        digits: int = 6,
        period: int = 30,
        algorithm: TotpAlgorithm = "SHA1",
    ) -> str:
        """Generate an ``otpauth://totp/...`` URI via ``pyotp``.

        Args:
            secret: Base32 shared secret.
            account_name: User identifier.
            issuer: Service/application display name.
            digits: OTP length.
            period: Time-step seconds.
            algorithm: HMAC digest name.

        Returns:
            Provisioning URI string.
        """
        pyotp = _require_pyotp()
        digest = getattr(hashlib, _HASH_ALGORITHMS[algorithm])
        totp = pyotp.TOTP(
            secret,
            digits=digits,
            interval=period,
            digest=digest,
        )
        return str(totp.provisioning_uri(name=account_name, issuer_name=issuer))


__all__ = [
    "PyOtpAdapter",
    "StdlibTotpAdapter",
]
