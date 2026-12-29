"""Unit tests for the FastAPI MFA & Passkey drop-in router."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hexastack_auth.adapters.mfa_fastapi import create_mfa_router
from hexastack_auth.adapters.mfa_memory import (
    InMemoryChallengeStore,
    InMemoryCredentialRepository,
    InMemoryTotpRepository,
)
from hexastack_auth.adapters.totp import StdlibTotpAdapter
from hexastack_auth.domain.mfa import PasskeyChallenge, WebAuthnCredential
from hexastack_auth.ports.mfa import PasskeyPort


class _FakePasskeyAdapter(PasskeyPort):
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
        ch = PasskeyChallenge(
            challenge="reg-ch-1",
            purpose="registration",
            rp_id="localhost",
            user_id=user_id,
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
        return {"rp": {"id": "localhost"}, "user": {"name": username}}, ch

    def verify_registration(
        self,
        *,
        credential: dict[str, object],
        challenge: PasskeyChallenge,
        label: str | None = None,
        discoverable: bool = True,
    ) -> WebAuthnCredential:
        return WebAuthnCredential(
            credential_id=str(credential["id"]),
            user_id=challenge.user_id or "unknown",
            public_key=b"pk-bytes",
            sign_count=0,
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
        ch = PasskeyChallenge(
            challenge="auth-ch-1",
            purpose="authentication",
            rp_id="localhost",
            user_id=user_id,
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
        return {"rpId": "localhost", "allowCount": len(allow_credentials)}, ch

    def verify_authentication(
        self,
        *,
        credential: dict[str, object],
        challenge: PasskeyChallenge,
        stored_credential: WebAuthnCredential,
    ) -> int:
        return stored_credential.sign_count + 1


def _build_client() -> tuple[TestClient, StdlibTotpAdapter]:
    totp = StdlibTotpAdapter()
    app = FastAPI()
    app.include_router(
        create_mfa_router(
            totp_port=totp,
            totp_repo=InMemoryTotpRepository(),
            passkey_port=_FakePasskeyAdapter(),
            challenge_store=InMemoryChallengeStore(),
            credential_repo=InMemoryCredentialRepository(),
        )
    )
    return TestClient(app), totp


def test_partial_ports_raise_value_error() -> None:
    with pytest.raises(ValueError, match="passkey_port"):
        create_mfa_router(passkey_port=_FakePasskeyAdapter())
    with pytest.raises(ValueError, match="totp_port"):
        create_mfa_router(totp_port=StdlibTotpAdapter())


def test_passkey_lifecycle_endpoints() -> None:
    client, _ = _build_client()

    begin = client.post(
        "/auth/passkeys/register/begin",
        json={"user_id": "alice", "username": "alice@example.com"},
    )
    assert begin.status_code == 200
    challenge = begin.json()["challenge"]

    finish = client.post(
        "/auth/passkeys/register/finish",
        json={
            "challenge": challenge,
            "credential": {"id": "cred-1"},
            "label": "MacBook",
        },
    )
    assert finish.status_code == 200
    assert finish.json()["credential_id"] == "cred-1"

    # Reusing the challenge fails
    replay = client.post(
        "/auth/passkeys/register/finish",
        json={"challenge": challenge, "credential": {"id": "cred-2"}},
    )
    assert replay.status_code == 400

    listed = client.get("/auth/passkeys/alice")
    assert listed.status_code == 200
    assert len(listed.json()["credentials"]) == 1

    login_begin = client.post("/auth/passkeys/login/begin", json={"user_id": "alice"})
    assert login_begin.status_code == 200
    auth_ch = login_begin.json()["challenge"]

    login_finish = client.post(
        "/auth/passkeys/login/finish",
        json={"challenge": auth_ch, "credential": {"id": "cred-1"}},
    )
    assert login_finish.status_code == 200
    assert login_finish.json()["verified"] is True
    assert login_finish.json()["sign_count"] == 1

    deleted = client.delete("/auth/passkeys/alice/cred-1")
    assert deleted.status_code == 200
    missing_delete = client.delete("/auth/passkeys/alice/cred-1")
    assert missing_delete.status_code == 404


def test_totp_and_recovery_code_endpoints() -> None:
    client, totp = _build_client()

    # Verify before enrolling returns 404
    assert (
        client.post(
            "/auth/mfa/totp/verify", json={"user_id": "alice", "code": "123456"}
        ).status_code
        == 404
    )

    enroll = client.post(
        "/auth/mfa/totp/enroll",
        json={"user_id": "alice", "account_name": "alice@example.com"},
    )
    assert enroll.status_code == 200
    secret = enroll.json()["secret"]
    assert enroll.json()["enabled"] is False

    code = totp.generate_code(secret=secret)
    verify = client.post(
        "/auth/mfa/totp/verify",
        json={"user_id": "alice", "code": code},
    )
    assert verify.status_code == 200
    assert verify.json()["enabled"] is True

    # Replay of same code fails with 401
    replay = client.post(
        "/auth/mfa/totp/verify",
        json={"user_id": "alice", "code": code},
    )
    assert replay.status_code == 401

    rc = client.post("/auth/mfa/recovery-codes", json={"user_id": "alice"})
    assert rc.status_code == 200
    codes = rc.json()["recovery_codes"]
    assert len(codes) == 10

    assert (
        client.post(
            "/auth/mfa/recovery-codes/verify",
            json={"user_id": "alice", "code": codes[0]},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/auth/mfa/recovery-codes/verify",
            json={"user_id": "alice", "code": codes[0]},
        ).status_code
        == 401
    )

    disabled = client.post("/auth/mfa/totp/disable", json={"user_id": "alice"})
    assert disabled.status_code == 200
    assert disabled.json()["disabled"] is True


@pytest.mark.parametrize("bad_window", [-1, -100, 6, 1000])
def test_totp_verify_rejects_out_of_bounds_valid_window(bad_window: int) -> None:
    client, _ = _build_client()
    response = client.post(
        "/auth/mfa/totp/verify",
        json={"user_id": "alice", "code": "123456", "valid_window": bad_window},
    )
    status_code = response.status_code
    assert status_code == 422
