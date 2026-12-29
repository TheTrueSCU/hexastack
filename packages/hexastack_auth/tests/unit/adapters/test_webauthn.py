"""Unit tests for PyWebAuthnAdapter using a mocked webauthn module."""

from __future__ import annotations

import base64
import json
import sys
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from hexastack_auth.adapters.webauthn import PyWebAuthnAdapter
from hexastack_auth.domain.exceptions import (
    ChallengeExpiredError,
    CloneDetectedError,
    PasskeyError,
)
from hexastack_auth.domain.mfa import PasskeyChallenge, WebAuthnCredential


def _fake_webauthn(
    *, reg_sign_count: int = 0, auth_sign_count: int = 2, fail: bool = False
) -> SimpleNamespace:
    class _Descriptor:
        def __init__(self, id: bytes) -> None:
            self.id = id

    class _Selection:
        def __init__(self, resident_key: str, user_verification: str) -> None:
            self.resident_key = resident_key
            self.user_verification = user_verification

    def _gen_reg(**kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(challenge=b"reg-challenge-bytes", rp=kwargs["rp_id"])

    def _gen_auth(**kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(challenge=b"auth-challenge-bytes", rp=kwargs["rp_id"])

    def _verify_reg(**kwargs: object) -> SimpleNamespace:
        if fail:
            raise RuntimeError("bad attestation")
        return SimpleNamespace(
            credential_id=b"cred-raw-id",
            credential_public_key=b"pub-key-bytes",
            sign_count=reg_sign_count,
            aaguid="aaguid-123",
        )

    def _verify_auth(**kwargs: object) -> SimpleNamespace:
        if fail:
            raise RuntimeError("bad assertion")
        return SimpleNamespace(new_sign_count=auth_sign_count)

    return SimpleNamespace(
        helpers=SimpleNamespace(
            structs=SimpleNamespace(
                PublicKeyCredentialDescriptor=_Descriptor,
                AuthenticatorSelectionCriteria=_Selection,
                ResidentKeyRequirement=lambda v: v,
                UserVerificationRequirement=lambda v: v,
            )
        ),
        generate_registration_options=_gen_reg,
        generate_authentication_options=_gen_auth,
        options_to_json=lambda opts: json.dumps(
            {
                "challenge": base64.urlsafe_b64encode(opts.challenge)
                .rstrip(b"=")
                .decode()
            }
        ),
        verify_registration_response=_verify_reg,
        verify_authentication_response=_verify_auth,
    )


class TestPyWebAuthnAdapter:
    def test_registration_and_authentication_happy_path(self) -> None:
        fake = _fake_webauthn(reg_sign_count=1, auth_sign_count=2)
        with patch.dict(sys.modules, {"webauthn": fake}):
            adapter = PyWebAuthnAdapter(
                rp_id="example.com",
                rp_name="Hexastack",
                origin="https://example.com",
            )
            opts, challenge = adapter.create_registration_options(
                user_id="alice",
                username="alice@example.com",
            )
            assert "challenge" in opts
            assert challenge.purpose == "registration"

            cred = adapter.verify_registration(
                credential={"id": "cred"},
                challenge=challenge,
                label="YubiKey 5",
                discoverable=False,
            )
            assert cred.user_id == "alice"
            assert cred.sign_count == 1
            assert cred.discoverable is False
            assert cred.label == "YubiKey 5"

            auth_opts, auth_ch = adapter.create_authentication_options(
                allow_credentials=[cred],
                user_id="alice",
            )
            assert "challenge" in auth_opts
            new_count = adapter.verify_authentication(
                credential={"id": cred.credential_id},
                challenge=auth_ch,
                stored_credential=cred,
            )
            assert new_count == 2

    def test_expired_and_clone_and_error_paths(self) -> None:
        fake_clone = _fake_webauthn(auth_sign_count=1)
        cred = WebAuthnCredential(
            credential_id="Y3JlZC1yYXctaWQ",
            user_id="alice",
            public_key=b"pk",
            sign_count=5,
        )
        expired = PasskeyChallenge(
            challenge="abc",
            purpose="registration",
            rp_id="example.com",
            user_id="alice",
            expires_at=datetime.now(UTC) - timedelta(seconds=10),
        )
        valid_auth = PasskeyChallenge(
            challenge="abc",
            purpose="authentication",
            rp_id="example.com",
            user_id="alice",
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
        with patch.dict(sys.modules, {"webauthn": fake_clone}):
            adapter = PyWebAuthnAdapter(
                rp_id="example.com",
                rp_name="Hexastack",
                origin="https://example.com",
            )
            with pytest.raises(ChallengeExpiredError):
                adapter.verify_registration(credential={}, challenge=expired)
            with pytest.raises(ChallengeExpiredError):
                adapter.verify_authentication(
                    credential={}, challenge=expired, stored_credential=cred
                )
            with pytest.raises(CloneDetectedError):
                adapter.verify_authentication(
                    credential={}, challenge=valid_auth, stored_credential=cred
                )

        fake_fail = _fake_webauthn(fail=True)
        valid_reg = PasskeyChallenge(
            challenge="abc",
            purpose="registration",
            rp_id="example.com",
            user_id="alice",
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
        with patch.dict(sys.modules, {"webauthn": fake_fail}):
            adapter = PyWebAuthnAdapter(
                rp_id="example.com",
                rp_name="Hexastack",
                origin="https://example.com",
            )
            with pytest.raises(PasskeyError):
                adapter.verify_registration(credential={}, challenge=valid_reg)
            with pytest.raises(PasskeyError):
                adapter.verify_authentication(
                    credential={}, challenge=valid_auth, stored_credential=cred
                )

    @pytest.mark.parametrize(
        ("stored_count", "new_count", "should_raise"),
        [
            (0, 0, False),  # Platform authenticators without counters
            (0, 1, False),  # Initial increment from zero
            (5, 5, True),  # Non-incrementing non-zero counter
            (5, 4, True),  # Rollback
            (0xFFFFFFFF, 0xFFFFFFFF, True),  # Max 32-bit uint non-increment
            (0xFFFFFFFF, 0, True),  # 32-bit wraparound/overflow to zero
        ],
    )
    def test_sign_count_boundary_clone_detection(
        self,
        stored_count: int,
        new_count: int,
        should_raise: bool,
    ) -> None:
        fake = _fake_webauthn(auth_sign_count=new_count)
        cred = WebAuthnCredential(
            credential_id="Y3JlZC1yYXctaWQ",
            user_id="alice",
            public_key=b"pk",
            sign_count=stored_count,
        )
        valid_auth = PasskeyChallenge(
            challenge="abc",
            purpose="authentication",
            rp_id="example.com",
            user_id="alice",
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
        with patch.dict(sys.modules, {"webauthn": fake}):
            adapter = PyWebAuthnAdapter(
                rp_id="example.com",
                rp_name="Hexastack",
                origin="https://example.com",
            )
            if should_raise:
                with pytest.raises(CloneDetectedError):
                    adapter.verify_authentication(
                        credential={}, challenge=valid_auth, stored_credential=cred
                    )
            else:
                result = adapter.verify_authentication(
                    credential={}, challenge=valid_auth, stored_credential=cred
                )
                assert result == new_count
