"""WebAuthn / FIDO2 Passkey adapter powered by the optional ``webauthn`` package.

Notes/Architectural Intent:
    Uses ``require_dependency("webauthn", extra="webauthn", ...)`` so base
    ``hexastack-auth`` remains lightweight. Supports both passwordless discoverable
    passkeys and non-resident FIDO2 hardware security keys (e.g., YubiKeys).
"""

from __future__ import annotations

import base64
import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from hexastack_auth.domain.exceptions import (
    ChallengeExpiredError,
    CloneDetectedError,
    PasskeyError,
)
from hexastack_auth.domain.mfa import PasskeyChallenge, WebAuthnCredential
from hexastack_auth.ports.mfa import PasskeyPort
from hexastack_core.utils import require_dependency


def _require_webauthn() -> Any:
    return require_dependency(
        "webauthn",
        extra="webauthn",
        package="hexastack-auth",
        feature_name="PyWebAuthnAdapter",
    )


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * ((4 - len(value) % 4) % 4)
    return base64.urlsafe_b64decode((value + padding).encode("ascii"))


class PyWebAuthnAdapter(PasskeyPort):
    """Production WebAuthn/FIDO2 adapter wrapping ``py_webauthn`` (``webauthn``).

    Notes/Architectural Intent:
        Converts ``py_webauthn`` option structs into JSON-serializable dicts ready
        for browser ``navigator.credentials.create()`` / ``.get()`` calls, and maps
        verifier failures to domain ``PasskeyError`` / ``CloneDetectedError``.
    """

    def __init__(
        self,
        *,
        rp_id: str,
        rp_name: str,
        origin: str | list[str],
        challenge_ttl_seconds: int = 300,
    ) -> None:
        """Initialize Relying Party configuration.

        Args:
            rp_id: Relying Party domain ID (e.g., ``"example.com"`` or ``"localhost"``).
            rp_name: Human-readable service name shown by authenticators.
            origin: Expected origin URL (or list of origins) for WebAuthn verification.
            challenge_ttl_seconds: Lifetime of generated ceremony challenges.
        """
        self._rp_id = rp_id
        self._rp_name = rp_name
        self._origin = origin
        self._challenge_ttl = timedelta(seconds=max(30, challenge_ttl_seconds))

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
        """Create JSON-ready WebAuthn registration options and a ceremony challenge.

        Args:
            user_id: Stable domain user identifier.
            username: User login name (e.g., email address).
            display_name: Human-readable display name.
            exclude_credentials: Existing credentials to prevent duplicate enrollment.
            resident_key: ``required`` / ``preferred`` / ``discouraged``.
            user_verification: ``required`` / ``preferred`` / ``discouraged``.

        Returns:
            Tuple of ``(options_dict, passkey_challenge)``.
        """
        wa = _require_webauthn()
        structs = wa.helpers.structs
        excluded = [
            structs.PublicKeyCredentialDescriptor(id=_b64url_decode(c.credential_id))
            for c in exclude_credentials
        ]
        options = wa.generate_registration_options(
            rp_id=self._rp_id,
            rp_name=self._rp_name,
            user_id=user_id.encode("utf-8"),
            user_name=username,
            user_display_name=display_name or username,
            exclude_credentials=excluded or None,
            authenticator_selection=structs.AuthenticatorSelectionCriteria(
                resident_key=structs.ResidentKeyRequirement(resident_key),
                user_verification=structs.UserVerificationRequirement(
                    user_verification
                ),
            ),
        )
        challenge_b64 = _b64url_encode(options.challenge)
        challenge = PasskeyChallenge(
            challenge=challenge_b64,
            purpose="registration",
            rp_id=self._rp_id,
            user_id=user_id,
            expires_at=datetime.now(UTC) + self._challenge_ttl,
        )
        options_dict: dict[str, object] = json.loads(wa.options_to_json(options))
        return options_dict, challenge

    def verify_registration(
        self,
        *,
        credential: dict[str, object],
        challenge: PasskeyChallenge,
        label: str | None = None,
        discoverable: bool = True,
    ) -> WebAuthnCredential:
        """Verify an attestation response against a registration challenge.

        Args:
            credential: JSON-decoded ``PublicKeyCredential`` response.
            challenge: Previously stored single-use registration challenge.
            label: Optional user-facing device label.
            discoverable: Whether the registered credential is a resident passkey.

        Returns:
            Verified ``WebAuthnCredential`` ready for persistence.

        Raises:
            ChallengeExpiredError: If ``challenge`` is expired or wrong purpose.
            PasskeyError: If verification fails.
        """
        if challenge.purpose != "registration" or challenge.is_expired():
            raise ChallengeExpiredError("Registration challenge is invalid or expired.")
        if challenge.user_id is None:
            raise PasskeyError("Registration challenge is missing user_id.")

        wa = _require_webauthn()
        try:
            verified = wa.verify_registration_response(
                credential=credential,
                expected_challenge=_b64url_decode(challenge.challenge),
                expected_rp_id=self._rp_id,
                expected_origin=self._origin,
            )
        except Exception as exc:
            raise PasskeyError(
                f"Passkey registration verification failed: {exc}"
            ) from exc

        return WebAuthnCredential(
            credential_id=_b64url_encode(verified.credential_id),
            user_id=challenge.user_id,
            public_key=bytes(verified.credential_public_key),
            sign_count=int(verified.sign_count),
            aaguid=str(verified.aaguid) if getattr(verified, "aaguid", None) else None,
            label=label,
            discoverable=discoverable,
        )

    def create_authentication_options(
        self,
        *,
        allow_credentials: Sequence[WebAuthnCredential] = (),
        user_id: str | None = None,
        user_verification: str = "preferred",
    ) -> tuple[dict[str, object], PasskeyChallenge]:
        """Create JSON-ready WebAuthn authentication options and ceremony challenge.

        Args:
            allow_credentials: Allowed credentials for non-discoverable 2FA assertion.
            user_id: Optional user ID bound to a 2FA security-key ceremony.
            user_verification: ``required`` / ``preferred`` / ``discouraged``.

        Returns:
            Tuple of ``(options_dict, passkey_challenge)``.
        """
        wa = _require_webauthn()
        structs = wa.helpers.structs
        allowed = [
            structs.PublicKeyCredentialDescriptor(id=_b64url_decode(c.credential_id))
            for c in allow_credentials
        ]
        options = wa.generate_authentication_options(
            rp_id=self._rp_id,
            allow_credentials=allowed or None,
            user_verification=structs.UserVerificationRequirement(user_verification),
        )
        challenge_b64 = _b64url_encode(options.challenge)
        challenge = PasskeyChallenge(
            challenge=challenge_b64,
            purpose="authentication",
            rp_id=self._rp_id,
            user_id=user_id,
            expires_at=datetime.now(UTC) + self._challenge_ttl,
        )
        options_dict: dict[str, object] = json.loads(wa.options_to_json(options))
        return options_dict, challenge

    def verify_authentication(
        self,
        *,
        credential: dict[str, object],
        challenge: PasskeyChallenge,
        stored_credential: WebAuthnCredential,
    ) -> int:
        """Verify an assertion response against a stored credential.

        Args:
            credential: JSON-decoded assertion response from browser navigator API.
            challenge: Previously stored single-use authentication challenge.
            stored_credential: Persisted credential matching the asserted ID.

        Returns:
            New authenticator ``sign_count``.

        Raises:
            ChallengeExpiredError: If ``challenge`` is expired or wrong purpose.
            CloneDetectedError: If the authenticator counter regressed.
            PasskeyError: If cryptographic assertion verification fails.
        """
        if challenge.purpose != "authentication" or challenge.is_expired():
            raise ChallengeExpiredError(
                "Authentication challenge is invalid or expired."
            )

        wa = _require_webauthn()
        try:
            verified = wa.verify_authentication_response(
                credential=credential,
                expected_challenge=_b64url_decode(challenge.challenge),
                expected_rp_id=self._rp_id,
                expected_origin=self._origin,
                credential_public_key=stored_credential.public_key,
                credential_current_sign_count=stored_credential.sign_count,
            )
        except Exception as exc:
            raise PasskeyError(
                f"Passkey authentication verification failed: {exc}"
            ) from exc

        new_count = int(verified.new_sign_count)
        if (
            stored_credential.sign_count > 0 or new_count > 0
        ) and new_count <= stored_credential.sign_count:
            msg = (
                f"Potential cloned authenticator detected for "
                f"'{stored_credential.credential_id}': "
                f"sign_count {new_count} <= {stored_credential.sign_count}."
            )
            raise CloneDetectedError(msg)
        return new_count


__all__ = [
    "PyWebAuthnAdapter",
]
