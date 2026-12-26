"""Abstract port interfaces for Passkeys (WebAuthn/FIDO2) and TOTP 2FA.

Notes/Architectural Intent:
    Separates ceremony verification, challenge TTL storage, credential persistence,
    and TOTP/recovery-code cryptography from concrete libraries (``webauthn``,
    ``pyotp``, stdlib HMAC) and storage engines (memory, SQL, Redis).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import datetime

from hexastack_auth.domain.mfa import (
    MfaRecoveryCode,
    PasskeyChallenge,
    TotpAlgorithm,
    TotpEnrollment,
    WebAuthnCredential,
)


class ChallengeStorePort(ABC):
    """Abstract short-lived, single-use store for WebAuthn ceremony challenges.

    Notes/Architectural Intent:
        ``consume`` must remove the challenge atomically so concurrent replay
        requests cannot reuse the same challenge twice.
    """

    @abstractmethod
    def store(self, challenge: PasskeyChallenge) -> None:
        """Persist a newly issued WebAuthn challenge.

        Args:
            challenge: Challenge metadata including expiry and purpose.
        """

    @abstractmethod
    def consume(
        self,
        challenge_value: str,
        *,
        purpose: str | None = None,
        now: datetime | None = None,
    ) -> PasskeyChallenge | None:
        """Atomically retrieve and delete a non-expired challenge.

        Args:
            challenge_value: Base64url challenge string submitted by the client.
            purpose: Optional expected purpose (``registration`` or ``authentication``).
            now: Optional explicit UTC timestamp for deterministic testing.

        Returns:
            The matching ``PasskeyChallenge`` if present, unexpired, and matching
            ``purpose``; ``None`` otherwise.
        """


class CredentialRepositoryPort(ABC):
    """Abstract repository for WebAuthn/FIDO2 credentials registered per user.

    Notes/Architectural Intent:
        Supports multiple passkeys and hardware security keys per user, plus
        atomic ``sign_count`` updates for clone detection.
    """

    @abstractmethod
    def save(self, credential: WebAuthnCredential) -> None:
        """Persist or overwrite a WebAuthn credential.

        Args:
            credential: Verified credential record to store.
        """

    @abstractmethod
    def get_by_id(self, credential_id: str) -> WebAuthnCredential | None:
        """Look up a WebAuthn credential by its base64url credential ID.

        Args:
            credential_id: Base64url-encoded credential identifier.

        Returns:
            Matching ``WebAuthnCredential`` or ``None`` if not found.
        """

    @abstractmethod
    def list_by_user(self, user_id: str) -> list[WebAuthnCredential]:
        """List all credentials registered for a user.

        Args:
            user_id: Domain user identifier.

        Returns:
            List of ``WebAuthnCredential`` instances owned by ``user_id``.
        """

    @abstractmethod
    def update_sign_count(
        self,
        credential_id: str,
        new_sign_count: int,
        *,
        last_used_at: datetime | None = None,
    ) -> WebAuthnCredential:
        """Update the persisted signature counter after a valid assertion.

        Args:
            credential_id: Base64url-encoded credential identifier.
            new_sign_count: New monotonic sign counter from the authenticator.
            last_used_at: Optional UTC timestamp of this authentication event.

        Returns:
            Updated ``WebAuthnCredential`` instance.

        Raises:
            CredentialNotFoundError: If ``credential_id`` does not exist.
            CloneDetectedError: If ``new_sign_count`` regresses below the stored value
                when either counter is non-zero.
        """

    @abstractmethod
    def delete(self, credential_id: str, *, user_id: str | None = None) -> bool:
        """Revoke and remove a WebAuthn credential.

        Args:
            credential_id: Base64url-encoded credential identifier.
            user_id: Optional owner constraint to prevent cross-user revocation.

        Returns:
            True if a credential was deleted, False otherwise.
        """


class PasskeyPort(ABC):
    """Abstract port for WebAuthn/FIDO2 registration and authentication ceremonies.

    Notes/Architectural Intent:
        Supports both passwordless discoverable passkeys and non-resident
        FIDO2 hardware security keys (e.g., YubiKeys) via ``resident_key`` and
        ``allow_credentials`` parameters.
    """

    @abstractmethod
    def create_registration_options(
        self,
        *,
        user_id: str,
        username: str,
        display_name: str | None = None,
        exclude_credentials: Sequence[WebAuthnCredential] = (),
        resident_key: str = "preferred",
        user_verification: str = "preferred",
    ) -> tuple[dict[str, object], PasskeyChallenge]:
        """Build WebAuthn ``PublicKeyCredentialCreationOptions`` and challenge.

        Args:
            user_id: Stable domain user identifier.
            username: Login name (e.g., email address).
            display_name: Human-readable display name shown by authenticators.
            exclude_credentials: Already-registered credentials to avoid duplicates.
            resident_key: WebAuthn resident key requirement (``required``/``preferred``/``discouraged``).
            user_verification: WebAuthn user verification mode.

        Returns:
            Tuple of ``(options_json_dict, passkey_challenge)``.
        """

    @abstractmethod
    def verify_registration(
        self,
        *,
        credential: dict[str, object],
        challenge: PasskeyChallenge,
        label: str | None = None,
        discoverable: bool = True,
    ) -> WebAuthnCredential:
        """Verify an attestation response and return a ``WebAuthnCredential``.

        Args:
            credential: JSON-decoded ``PublicKeyCredential`` from browser navigator API.
            challenge: Previously stored single-use registration challenge.
            label: Optional user-facing label (e.g., ``"MacBook Touch ID"``).
            discoverable: Whether the credential is a resident passkey.

        Returns:
            Verified ``WebAuthnCredential`` ready for persistence.

        Raises:
            PasskeyError: If attestation verification fails.
            ChallengeExpiredError: If ``challenge`` is expired or wrong purpose.
        """

    @abstractmethod
    def create_authentication_options(
        self,
        *,
        allow_credentials: Sequence[WebAuthnCredential] = (),
        user_id: str | None = None,
        user_verification: str = "preferred",
    ) -> tuple[dict[str, object], PasskeyChallenge]:
        """Build WebAuthn ``PublicKeyCredentialRequestOptions`` and challenge.

        Args:
            allow_credentials: Allowed credentials for non-discoverable 2FA assertion.
                Leave empty for passwordless discoverable passkey login.
            user_id: Optional user ID when initiating a 2FA security-key assertion.
            user_verification: WebAuthn user verification mode.

        Returns:
            Tuple of ``(options_json_dict, passkey_challenge)``.
        """

    @abstractmethod
    def verify_authentication(
        self,
        *,
        credential: dict[str, object],
        challenge: PasskeyChallenge,
        stored_credential: WebAuthnCredential,
    ) -> int:
        """Verify a WebAuthn assertion response against a stored credential.

        Args:
            credential: JSON-decoded assertion response from browser navigator API.
            challenge: Previously stored single-use authentication challenge.
            stored_credential: Persisted credential matching the asserted ID.

        Returns:
            New authenticator ``sign_count`` to persist.

        Raises:
            PasskeyError: If cryptographic assertion verification fails.
            ChallengeExpiredError: If ``challenge`` is expired or wrong purpose.
            CloneDetectedError: If the returned ``sign_count`` regresses.
        """


class TotpPort(ABC):
    """Abstract port for RFC 6238 TOTP generation, verification, and recovery codes.

    Notes/Architectural Intent:
        Decouples TOTP verification from specific implementations (pure stdlib
        HMAC vs. ``pyotp``) while enforcing time-step replay protection.
    """

    @abstractmethod
    def generate_secret(self, nbytes: int = 20) -> str:
        """Generate a Base32-encoded CSPRNG shared secret for TOTP enrollment.

        Args:
            nbytes: Entropy length in bytes (default 20 = 160 bits per RFC 4226).

        Returns:
            Unpadded uppercase Base32 secret string.
        """

    @abstractmethod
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
        """Construct an ``otpauth://totp/...`` URI suitable for QR code rendering.

        Args:
            secret: Base32 shared secret.
            account_name: User identifier (e.g., email address).
            issuer: Service/application name displayed in authenticator apps.
            digits: OTP length (6 or 8).
            period: Time-step duration in seconds.
            algorithm: HMAC digest algorithm.

        Returns:
            RFC-compliant ``otpauth://totp/`` provisioning URI.
        """

    @abstractmethod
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
        """Verify a TOTP code and return its matched integer time-step.

        Args:
            secret: Base32 shared secret.
            code: Candidate OTP code submitted by the user.
            valid_window: Allowed clock-skew steps on either side of current step.
            digits: Expected OTP digit count (6 or 8).
            period: Time-step duration in seconds.
            algorithm: HMAC digest algorithm.
            last_used_step: Last accepted time-step for replay protection.
            now: Optional explicit UTC timestamp for deterministic testing.

        Returns:
            Matched integer time-step (caller should persist as ``last_used_step``).

        Raises:
            InvalidMfaCodeError: If the code does not match any step in window.
            MfaReplayError: If the matched step is ``<= last_used_step``.
        """

    @abstractmethod
    def generate_recovery_codes(self, count: int = 10) -> list[str]:
        """Generate single-use human-readable MFA recovery codes.

        Args:
            count: Number of recovery codes to produce (default 10).

        Returns:
            List of plaintext recovery codes to display once to the user.
        """

    @abstractmethod
    def hash_recovery_code(self, code: str) -> str:
        """Compute a secure hash of a normalized MFA recovery code.

        Args:
            code: Plaintext recovery code.

        Returns:
            Encoded hash string safe for persistent storage.
        """

    @abstractmethod
    def verify_recovery_code(self, code: str, code_hash: str) -> bool:
        """Verify a plaintext recovery code against a stored hash.

        Args:
            code: Candidate plaintext recovery code.
            code_hash: Previously stored recovery code hash.

        Returns:
            True if the code matches the hash, False otherwise.
        """


class TotpRepositoryPort(ABC):
    """Abstract persistence port for TOTP enrollments and hashed recovery codes.

    Notes/Architectural Intent:
        Keeps TOTP replay state (``last_used_step``) and single-use recovery code
        consumption independent of any concrete database or cache engine.
    """

    @abstractmethod
    def save_enrollment(self, enrollment: TotpEnrollment) -> None:
        """Persist or overwrite a user's TOTP enrollment record.

        Args:
            enrollment: TOTP enrollment state.
        """

    @abstractmethod
    def get_enrollment(self, user_id: str) -> TotpEnrollment | None:
        """Retrieve a user's TOTP enrollment record, if present.

        Args:
            user_id: Domain user identifier.

        Returns:
            Stored ``TotpEnrollment`` or ``None``.
        """

    @abstractmethod
    def delete_enrollment(self, user_id: str) -> bool:
        """Remove a user's TOTP enrollment record.

        Args:
            user_id: Domain user identifier.

        Returns:
            True if an enrollment existed and was deleted, False otherwise.
        """

    @abstractmethod
    def update_last_used_step(self, user_id: str, step: int) -> TotpEnrollment:
        """Persist the latest accepted TOTP time-step for replay prevention.

        Args:
            user_id: Domain user identifier.
            step: Accepted integer time-step.

        Returns:
            Updated ``TotpEnrollment`` record.

        Raises:
            InvalidMfaCodeError: If no enrollment exists for ``user_id``.
        """

    @abstractmethod
    def save_recovery_codes(
        self,
        user_id: str,
        codes: Sequence[MfaRecoveryCode],
    ) -> None:
        """Replace all stored recovery codes for a user.

        Args:
            user_id: Domain user identifier.
            codes: New sequence of hashed ``MfaRecoveryCode`` records.
        """

    @abstractmethod
    def list_recovery_codes(self, user_id: str) -> list[MfaRecoveryCode]:
        """List stored recovery code records for a user.

        Args:
            user_id: Domain user identifier.

        Returns:
            List of ``MfaRecoveryCode`` instances (unused and used).
        """

    @abstractmethod
    def mark_recovery_code_used(
        self,
        user_id: str,
        code_hash: str,
        *,
        used_at: datetime | None = None,
    ) -> bool:
        """Atomically mark a matching unused recovery code as consumed.

        Args:
            user_id: Domain user identifier.
            code_hash: Hash of the matched recovery code.
            used_at: Optional explicit UTC timestamp for deterministic testing.

        Returns:
            True if the code was unused and marked consumed, False otherwise.
        """


__all__ = [
    "ChallengeStorePort",
    "CredentialRepositoryPort",
    "PasskeyPort",
    "TotpPort",
    "TotpRepositoryPort",
]
