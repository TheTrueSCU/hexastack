"""Pure domain models for Passkeys (WebAuthn/FIDO2) and TOTP multi-factor auth.

Notes/Architectural Intent:
    Maintains zero external dependencies so domain aggregates and ceremony state
    objects remain transport- and storage-agnostic across FastAPI, NiceGUI,
    in-memory test harnesses, and database adapters.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

ChallengePurpose = Literal["registration", "authentication"]
TotpAlgorithm = Literal["SHA1", "SHA256", "SHA512"]


@dataclass(frozen=True, slots=True)
class WebAuthnCredential:
    """Registered WebAuthn/FIDO2 credential (discoverable passkey or security key).

    Notes/Architectural Intent:
        Tracks ``sign_count`` monotonically for authenticator clone detection and
        stores ``aaguid``/``transports`` for device labeling and UX hints.
    """

    credential_id: str
    user_id: str
    public_key: bytes
    sign_count: int = 0
    transports: tuple[str, ...] = ()
    aaguid: str | None = None
    label: str | None = None
    discoverable: bool = True
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    last_used_at: datetime | None = None

    def __post_init__(self) -> None:
        """Validate core credential invariants at construction time."""
        if not self.credential_id.strip():
            msg = "WebAuthnCredential.credential_id cannot be empty."
            raise ValueError(msg)
        if not self.user_id.strip():
            msg = "WebAuthnCredential.user_id cannot be empty."
            raise ValueError(msg)
        if not self.public_key:
            msg = "WebAuthnCredential.public_key cannot be empty."
            raise ValueError(msg)
        if self.sign_count < 0:
            msg = "WebAuthnCredential.sign_count cannot be negative."
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class PasskeyChallenge:
    """Single-use, short-lived challenge bound to a WebAuthn ceremony.

    Notes/Architectural Intent:
        ``user_id`` is optional for discoverable (passwordless) authentication
        where the authenticator supplies the user handle in the assertion response.
    """

    challenge: str
    purpose: ChallengePurpose
    rp_id: str
    expires_at: datetime
    user_id: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        """Validate challenge invariants at construction time."""
        if not self.challenge.strip():
            msg = "PasskeyChallenge.challenge cannot be empty."
            raise ValueError(msg)
        if not self.rp_id.strip():
            msg = "PasskeyChallenge.rp_id cannot be empty."
            raise ValueError(msg)

    def is_expired(self, *, now: datetime | None = None) -> bool:
        """Check whether the challenge has expired relative to UTC time.

        Args:
            now: Optional explicit UTC timestamp for deterministic testing.

        Returns:
            True if current time is greater than or equal to ``expires_at``.

        Notes/Architectural Intent:
            Supports injectable clock timestamps to keep expiration checks
            deterministic in unit and property-based tests.
        """
        current = now if now is not None else datetime.now(UTC)
        return current >= self.expires_at


@dataclass(frozen=True, slots=True)
class TotpEnrollment:
    """RFC 6238 TOTP enrollment record for a user account.

    Notes/Architectural Intent:
        Stores ``last_used_step`` to reject replayed TOTP codes within the same
        time window (RFC 6238 §5.2). ``secret`` should be encrypted at rest by
        persistent repository adapters.
    """

    user_id: str
    secret: str
    issuer: str
    account_name: str
    digits: int = 6
    period: int = 30
    algorithm: TotpAlgorithm = "SHA1"
    enabled: bool = False
    last_used_step: int | None = None
    verified_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        """Validate TOTP enrollment parameters at construction time."""
        if not self.user_id.strip():
            msg = "TotpEnrollment.user_id cannot be empty."
            raise ValueError(msg)
        if not self.secret.strip():
            msg = "TotpEnrollment.secret cannot be empty."
            raise ValueError(msg)
        if self.digits not in (6, 8):
            msg = f"TotpEnrollment.digits must be 6 or 8, got {self.digits}."
            raise ValueError(msg)
        if self.period <= 0:
            msg = f"TotpEnrollment.period must be positive, got {self.period}."
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class MfaRecoveryCode:
    """Single-use hashed MFA recovery code associated with a user.

    Notes/Architectural Intent:
        Only the salted/derived hash is persisted; plaintext recovery codes are
        shown once at generation time and never stored.
    """

    user_id: str
    code_hash: str
    used_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def is_used(self) -> bool:
        """Return whether this recovery code has already been consumed.

        Returns:
            True if ``used_at`` is populated.
        """
        return self.used_at is not None


__all__ = [
    "ChallengePurpose",
    "MfaRecoveryCode",
    "PasskeyChallenge",
    "TotpAlgorithm",
    "TotpEnrollment",
    "WebAuthnCredential",
]
