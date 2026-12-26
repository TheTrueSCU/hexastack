"""In-memory reference adapters for WebAuthn challenges, credentials, and TOTP state.

Notes/Architectural Intent:
    Provides thread-safe, zero-dependency in-memory implementations of
    ``ChallengeStorePort``, ``CredentialRepositoryPort``, and ``TotpRepositoryPort``
    for unit tests, local development, and single-process prototypes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from threading import Lock

from hexastack_auth.domain.exceptions import (
    CloneDetectedError,
    CredentialNotFoundError,
    InvalidMfaCodeError,
)
from hexastack_auth.domain.mfa import (
    MfaRecoveryCode,
    PasskeyChallenge,
    TotpEnrollment,
    WebAuthnCredential,
)
from hexastack_auth.ports.mfa import (
    ChallengeStorePort,
    CredentialRepositoryPort,
    TotpRepositoryPort,
)


class InMemoryChallengeStore(ChallengeStorePort):
    """Thread-safe in-memory single-use WebAuthn challenge store.

    Notes/Architectural Intent:
        Uses a lock around ``pop`` so concurrent verification calls cannot replay
        the same challenge value twice.
    """

    def __init__(self) -> None:
        """Initialize an empty challenge store."""
        self._lock = Lock()
        self._challenges: dict[str, PasskeyChallenge] = {}

    def store(self, challenge: PasskeyChallenge) -> None:
        """Store a newly issued WebAuthn challenge.

        Args:
            challenge: Challenge metadata including expiry and purpose.
        """
        with self._lock:
            self._challenges[challenge.challenge] = challenge

    def consume(
        self,
        challenge_value: str,
        *,
        purpose: str | None = None,
        now: datetime | None = None,
    ) -> PasskeyChallenge | None:
        """Atomically pop and validate a non-expired challenge.

        Args:
            challenge_value: Base64url challenge string submitted by the client.
            purpose: Optional expected purpose (``registration`` or ``authentication``).
            now: Optional explicit UTC timestamp for deterministic testing.

        Returns:
            Matching unexpired ``PasskeyChallenge``, or ``None``.
        """
        with self._lock:
            entry = self._challenges.pop(challenge_value, None)
        if entry is None:
            return None
        if entry.is_expired(now=now):
            return None
        if purpose is not None and entry.purpose != purpose:
            return None
        return entry


class InMemoryCredentialRepository(CredentialRepositoryPort):
    """Thread-safe in-memory repository for WebAuthn credentials.

    Notes/Architectural Intent:
        Enforces monotonic ``sign_count`` updates per WebAuthn §7.2 step 21 to
        detect cloned authenticators when either counter is non-zero.
    """

    def __init__(self) -> None:
        """Initialize an empty credential repository."""
        self._lock = Lock()
        self._credentials: dict[str, WebAuthnCredential] = {}

    def save(self, credential: WebAuthnCredential) -> None:
        """Persist or overwrite a WebAuthn credential.

        Args:
            credential: Verified credential record.
        """
        with self._lock:
            self._credentials[credential.credential_id] = credential

    def get_by_id(self, credential_id: str) -> WebAuthnCredential | None:
        """Retrieve a credential by its base64url identifier.

        Args:
            credential_id: Base64url-encoded credential ID.

        Returns:
            Matching ``WebAuthnCredential`` or ``None``.
        """
        with self._lock:
            return self._credentials.get(credential_id)

    def list_by_user(self, user_id: str) -> list[WebAuthnCredential]:
        """List all credentials registered to ``user_id``.

        Args:
            user_id: Domain user identifier.

        Returns:
            List of matching ``WebAuthnCredential`` objects.
        """
        with self._lock:
            return [
                cred for cred in self._credentials.values() if cred.user_id == user_id
            ]

    def update_sign_count(
        self,
        credential_id: str,
        new_sign_count: int,
        *,
        last_used_at: datetime | None = None,
    ) -> WebAuthnCredential:
        """Update ``sign_count`` monotonically and record ``last_used_at``.

        Args:
            credential_id: Base64url-encoded credential ID.
            new_sign_count: Counter reported by the authenticator assertion.
            last_used_at: Optional explicit UTC timestamp.

        Returns:
            Updated ``WebAuthnCredential`` instance.

        Raises:
            CredentialNotFoundError: If ``credential_id`` is unknown.
            CloneDetectedError: If the counter fails to advance when non-zero.
        """
        with self._lock:
            existing = self._credentials.get(credential_id)
            if existing is None:
                raise CredentialNotFoundError(credential_id)
            if (
                existing.sign_count > 0 or new_sign_count > 0
            ) and new_sign_count <= existing.sign_count:
                msg = (
                    f"Potential cloned authenticator detected for '{credential_id}': "
                    f"sign_count {new_sign_count} <= {existing.sign_count}."
                )
                raise CloneDetectedError(msg)
            updated = replace(
                existing,
                sign_count=new_sign_count,
                last_used_at=last_used_at or datetime.now(UTC),
            )
            self._credentials[credential_id] = updated
            return updated

    def delete(self, credential_id: str, *, user_id: str | None = None) -> bool:
        """Revoke and delete a stored credential.

        Args:
            credential_id: Base64url-encoded credential ID.
            user_id: Optional owner constraint to guard against cross-user deletion.

        Returns:
            True if deleted, False if not found or owner mismatched.
        """
        with self._lock:
            existing = self._credentials.get(credential_id)
            if existing is None:
                return False
            if user_id is not None and existing.user_id != user_id:
                return False
            del self._credentials[credential_id]
            return True


class InMemoryTotpRepository(TotpRepositoryPort):
    """Thread-safe in-memory repository for TOTP enrollments and recovery codes.

    Notes/Architectural Intent:
        Stores enrollment replay state (``last_used_step``) and single-use
        recovery code consumption atomically under a lock.
    """

    def __init__(self) -> None:
        """Initialize empty enrollment and recovery-code maps."""
        self._lock = Lock()
        self._enrollments: dict[str, TotpEnrollment] = {}
        self._recovery_codes: dict[str, list[MfaRecoveryCode]] = {}

    def save_enrollment(self, enrollment: TotpEnrollment) -> None:
        """Persist or overwrite a user's TOTP enrollment.

        Args:
            enrollment: TOTP enrollment record.
        """
        with self._lock:
            self._enrollments[enrollment.user_id] = enrollment

    def get_enrollment(self, user_id: str) -> TotpEnrollment | None:
        """Look up a user's TOTP enrollment.

        Args:
            user_id: Domain user identifier.

        Returns:
            Matching ``TotpEnrollment`` or ``None``.
        """
        with self._lock:
            return self._enrollments.get(user_id)

    def delete_enrollment(self, user_id: str) -> bool:
        """Remove a user's TOTP enrollment and associated recovery codes.

        Args:
            user_id: Domain user identifier.

        Returns:
            True if an enrollment was removed, False otherwise.
        """
        with self._lock:
            existed = self._enrollments.pop(user_id, None) is not None
            self._recovery_codes.pop(user_id, None)
            return existed

    def update_last_used_step(self, user_id: str, step: int) -> TotpEnrollment:
        """Update the latest accepted TOTP time-step.

        Args:
            user_id: Domain user identifier.
            step: Accepted integer time-step.

        Returns:
            Updated ``TotpEnrollment``.

        Raises:
            InvalidMfaCodeError: If the user has no enrollment record.
        """
        with self._lock:
            existing = self._enrollments.get(user_id)
            if existing is None:
                raise InvalidMfaCodeError(f"No TOTP enrollment for user '{user_id}'.")
            updated = replace(existing, last_used_step=step)
            self._enrollments[user_id] = updated
            return updated

    def save_recovery_codes(
        self,
        user_id: str,
        codes: Sequence[MfaRecoveryCode],
    ) -> None:
        """Replace all recovery codes stored for ``user_id``.

        Args:
            user_id: Domain user identifier.
            codes: Sequence of hashed ``MfaRecoveryCode`` records.
        """
        with self._lock:
            self._recovery_codes[user_id] = list(codes)

    def list_recovery_codes(self, user_id: str) -> list[MfaRecoveryCode]:
        """List all recovery code records for ``user_id``.

        Args:
            user_id: Domain user identifier.

        Returns:
            Shallow copy of the user's ``MfaRecoveryCode`` records.
        """
        with self._lock:
            return list(self._recovery_codes.get(user_id, ()))

    def mark_recovery_code_used(
        self,
        user_id: str,
        code_hash: str,
        *,
        used_at: datetime | None = None,
    ) -> bool:
        """Atomically consume an unused matching recovery code.

        Args:
            user_id: Domain user identifier.
            code_hash: Stored hash of the matched recovery code.
            used_at: Optional explicit UTC timestamp.

        Returns:
            True if an unused code was marked consumed, False otherwise.
        """
        with self._lock:
            records = self._recovery_codes.get(user_id)
            if not records:
                return False
            for idx, rec in enumerate(records):
                if rec.code_hash == code_hash and not rec.is_used:
                    records[idx] = replace(rec, used_at=used_at or datetime.now(UTC))
                    return True
            return False


__all__ = [
    "InMemoryChallengeStore",
    "InMemoryCredentialRepository",
    "InMemoryTotpRepository",
]
