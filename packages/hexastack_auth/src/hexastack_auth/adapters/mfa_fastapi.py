"""FastAPI drop-in router for Passkeys (WebAuthn/FIDO2) and TOTP 2FA.

Notes/Architectural Intent:
    Exposes standard JSON endpoints for WebAuthn registration/authentication
    ceremonies, TOTP enrollment/verification/disablement, and single-use recovery
    codes. Dependencies are injected via ports so applications can swap memory,
    SQL, Redis, stdlib TOTP, ``pyotp``, or ``py_webauthn`` without changing routes.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from enum import Enum
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from hexastack_auth.domain.exceptions import (
    AuthError,
    ChallengeExpiredError,
    CloneDetectedError,
    CredentialNotFoundError,
    InvalidMfaCodeError,
    MfaReplayError,
    PasskeyError,
)
from hexastack_auth.domain.mfa import MfaRecoveryCode, TotpEnrollment
from hexastack_auth.ports.mfa import (
    ChallengeStorePort,
    CredentialRepositoryPort,
    PasskeyPort,
    TotpPort,
    TotpRepositoryPort,
)
from hexastack_core.utils.imports import require_dependency

if TYPE_CHECKING:
    from fastapi import APIRouter


def _require_fastapi() -> Any:
    return require_dependency(
        "fastapi",
        extra="fastapi",
        package="hexastack-auth",
        feature_name="FastAPI MFA router",
    )


class PasskeyRegisterBeginRequest(BaseModel):
    """Request payload to begin WebAuthn passkey or security-key registration."""

    user_id: str
    username: str
    display_name: str | None = None
    resident_key: str = "preferred"
    user_verification: str = "preferred"


class PasskeyRegisterFinishRequest(BaseModel):
    """Request payload completing WebAuthn registration with authenticator response."""

    challenge: str
    credential: dict[str, Any]
    label: str | None = None
    discoverable: bool = True


class PasskeyLoginBeginRequest(BaseModel):
    """Request payload to begin WebAuthn authentication (passwordless or 2FA)."""

    user_id: str | None = None
    user_verification: str = "preferred"


class PasskeyLoginFinishRequest(BaseModel):
    """Request payload completing WebAuthn authentication."""

    challenge: str
    credential: dict[str, Any]


class TotpEnrollRequest(BaseModel):
    """Request payload initiating RFC 6238 TOTP enrollment."""

    user_id: str
    account_name: str
    issuer: str = "Hexastack"


class TotpVerifyRequest(BaseModel):
    """Request payload verifying a 6- or 8-digit TOTP code."""

    user_id: str
    code: str = Field(min_length=6, max_length=12)
    valid_window: int = Field(default=1, ge=0, le=5)


class TotpUserRequest(BaseModel):
    """Request payload identifying a user for TOTP management operations."""

    user_id: str


class RecoveryCodeVerifyRequest(BaseModel):
    """Request payload verifying and consuming a single-use recovery code."""

    user_id: str
    code: str = Field(min_length=4, max_length=32)


def _register_passkey_routes(
    router: APIRouter,
    *,
    passkey_port: PasskeyPort,
    challenge_store: ChallengeStorePort,
    credential_repo: CredentialRepositoryPort,
) -> None:
    from fastapi import HTTPException, status

    @router.post("/passkeys/register/begin")
    async def passkey_register_begin(
        req: PasskeyRegisterBeginRequest,
    ) -> dict[str, object]:
        existing = credential_repo.list_by_user(req.user_id)
        options, challenge = passkey_port.create_registration_options(
            user_id=req.user_id,
            username=req.username,
            display_name=req.display_name,
            exclude_credentials=existing,
            resident_key=req.resident_key,
            user_verification=req.user_verification,
        )
        challenge_store.store(challenge)
        return {"challenge": challenge.challenge, "options": options}

    @router.post("/passkeys/register/finish")
    async def passkey_register_finish(
        req: PasskeyRegisterFinishRequest,
    ) -> dict[str, object]:
        stored_challenge = challenge_store.consume(
            req.challenge, purpose="registration"
        )
        if stored_challenge is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid, consumed, or expired registration challenge.",
            )
        try:
            cred = passkey_port.verify_registration(
                credential=req.credential,
                challenge=stored_challenge,
                label=req.label,
                discoverable=req.discoverable,
            )
        except (ChallengeExpiredError, PasskeyError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc
        credential_repo.save(cred)
        return {
            "credential_id": cred.credential_id,
            "user_id": cred.user_id,
            "label": cred.label,
            "discoverable": cred.discoverable,
        }

    @router.post("/passkeys/login/begin")
    async def passkey_login_begin(
        req: PasskeyLoginBeginRequest,
    ) -> dict[str, object]:
        allow_creds = credential_repo.list_by_user(req.user_id) if req.user_id else ()
        options, challenge = passkey_port.create_authentication_options(
            allow_credentials=allow_creds,
            user_id=req.user_id,
            user_verification=req.user_verification,
        )
        challenge_store.store(challenge)
        return {"challenge": challenge.challenge, "options": options}

    @router.post("/passkeys/login/finish")
    async def passkey_login_finish(
        req: PasskeyLoginFinishRequest,
    ) -> dict[str, object]:
        stored_challenge = challenge_store.consume(
            req.challenge, purpose="authentication"
        )
        if stored_challenge is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid, consumed, or expired authentication challenge.",
            )
        credential_id = str(req.credential.get("id") or "")
        stored_cred = credential_repo.get_by_id(credential_id)
        if stored_cred is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unknown WebAuthn credential.",
            )
        try:
            new_count = passkey_port.verify_authentication(
                credential=req.credential,
                challenge=stored_challenge,
                stored_credential=stored_cred,
            )
            credential_repo.update_sign_count(stored_cred.credential_id, new_count)
        except (CloneDetectedError, PasskeyError, CredentialNotFoundError) as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)
            ) from exc
        return {
            "verified": True,
            "user_id": stored_cred.user_id,
            "credential_id": stored_cred.credential_id,
            "sign_count": new_count,
        }

    @router.get("/passkeys/{user_id}")
    async def list_passkeys(user_id: str) -> dict[str, object]:
        creds = credential_repo.list_by_user(user_id)
        return {
            "credentials": [
                {
                    "credential_id": c.credential_id,
                    "label": c.label,
                    "discoverable": c.discoverable,
                    "sign_count": c.sign_count,
                    "transports": list(c.transports),
                }
                for c in creds
            ]
        }

    @router.delete("/passkeys/{user_id}/{credential_id}")
    async def revoke_passkey(user_id: str, credential_id: str) -> dict[str, object]:
        deleted = credential_repo.delete(credential_id, user_id=user_id)
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="WebAuthn credential not found.",
            )
        return {"deleted": True, "credential_id": credential_id}


def _register_totp_routes(
    router: APIRouter,
    *,
    totp_port: TotpPort,
    totp_repo: TotpRepositoryPort,
) -> None:
    from fastapi import HTTPException, status

    @router.post("/mfa/totp/enroll")
    async def totp_enroll(req: TotpEnrollRequest) -> dict[str, object]:
        secret = totp_port.generate_secret()
        enrollment = TotpEnrollment(
            user_id=req.user_id,
            secret=secret,
            issuer=req.issuer,
            account_name=req.account_name,
            enabled=False,
        )
        totp_repo.save_enrollment(enrollment)
        uri = totp_port.provisioning_uri(
            secret=secret,
            account_name=req.account_name,
            issuer=req.issuer,
            digits=enrollment.digits,
            period=enrollment.period,
            algorithm=enrollment.algorithm,
        )
        return {"secret": secret, "provisioning_uri": uri, "enabled": False}

    @router.post("/mfa/totp/verify")
    async def totp_verify(req: TotpVerifyRequest) -> dict[str, object]:
        enrollment = totp_repo.get_enrollment(req.user_id)
        if enrollment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No TOTP enrollment found for user.",
            )
        try:
            step = totp_port.verify_code(
                secret=enrollment.secret,
                code=req.code,
                valid_window=req.valid_window,
                digits=enrollment.digits,
                period=enrollment.period,
                algorithm=enrollment.algorithm,
                last_used_step=enrollment.last_used_step,
            )
        except (InvalidMfaCodeError, MfaReplayError, AuthError) as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)
            ) from exc

        updated = replace(
            enrollment,
            enabled=True,
            last_used_step=step,
            verified_at=enrollment.verified_at or datetime.now(UTC),
        )
        totp_repo.save_enrollment(updated)
        return {"verified": True, "enabled": True, "step": step}

    @router.post("/mfa/totp/disable")
    async def totp_disable(req: TotpUserRequest) -> dict[str, object]:
        deleted = totp_repo.delete_enrollment(req.user_id)
        return {"disabled": deleted}

    @router.post("/mfa/recovery-codes")
    async def generate_recovery_codes(req: TotpUserRequest) -> dict[str, object]:
        plain_codes = totp_port.generate_recovery_codes()
        hashed = [
            MfaRecoveryCode(
                user_id=req.user_id,
                code_hash=totp_port.hash_recovery_code(code),
            )
            for code in plain_codes
        ]
        totp_repo.save_recovery_codes(req.user_id, hashed)
        return {"recovery_codes": plain_codes}

    @router.post("/mfa/recovery-codes/verify")
    async def verify_recovery_code(
        req: RecoveryCodeVerifyRequest,
    ) -> dict[str, object]:
        records = totp_repo.list_recovery_codes(req.user_id)
        for rec in records:
            if (
                not rec.is_used
                and totp_port.verify_recovery_code(req.code, rec.code_hash)
                and totp_repo.mark_recovery_code_used(req.user_id, rec.code_hash)
            ):
                return {"verified": True}
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or already-used recovery code.",
        )


def create_mfa_router(
    *,
    totp_port: TotpPort | None = None,
    totp_repo: TotpRepositoryPort | None = None,
    passkey_port: PasskeyPort | None = None,
    challenge_store: ChallengeStorePort | None = None,
    credential_repo: CredentialRepositoryPort | None = None,
    prefix: str = "/auth",
    tags: list[str | Enum] | None = None,
) -> APIRouter:
    """Create a drop-in FastAPI ``APIRouter`` for Passkeys and TOTP 2FA.

    Args:
        totp_port: Optional ``TotpPort`` enabling ``/mfa/totp/*`` and recovery-code routes.
        totp_repo: Optional ``TotpRepositoryPort`` paired with ``totp_port``.
        passkey_port: Optional ``PasskeyPort`` enabling ``/passkeys/*`` routes.
        challenge_store: Optional ``ChallengeStorePort`` paired with ``passkey_port``.
        credential_repo: Optional ``CredentialRepositoryPort`` paired with ``passkey_port``.
        prefix: Route prefix (default ``"/auth"``).
        tags: OpenAPI tags list.

    Returns:
        Configured FastAPI ``APIRouter`` instance.

    Raises:
        ValueError: If only a partial subset of TOTP or Passkey ports is provided.
    """
    _require_fastapi()
    from fastapi import APIRouter

    router = APIRouter(prefix=prefix, tags=tags or ["MFA & Passkeys"])

    if (
        passkey_port is not None
        and challenge_store is not None
        and credential_repo is not None
    ):
        _register_passkey_routes(
            router,
            passkey_port=passkey_port,
            challenge_store=challenge_store,
            credential_repo=credential_repo,
        )
    elif any(p is not None for p in (passkey_port, challenge_store, credential_repo)):
        msg = (
            "passkey_port, challenge_store, and credential_repo must all be "
            "provided together."
        )
        raise ValueError(msg)

    if totp_port is not None and totp_repo is not None:
        _register_totp_routes(
            router,
            totp_port=totp_port,
            totp_repo=totp_repo,
        )
    elif any(p is not None for p in (totp_port, totp_repo)):
        msg = "totp_port and totp_repo must both be provided together."
        raise ValueError(msg)

    return router


__all__ = [
    "create_mfa_router",
    "PasskeyLoginBeginRequest",
    "PasskeyLoginFinishRequest",
    "PasskeyRegisterBeginRequest",
    "PasskeyRegisterFinishRequest",
    "RecoveryCodeVerifyRequest",
    "TotpEnrollRequest",
    "TotpUserRequest",
    "TotpVerifyRequest",
]
