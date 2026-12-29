"""Unit tests for in-memory MFA repositories and challenge store."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest

from hexastack_auth.adapters.mfa_memory import (
    InMemoryChallengeStore,
    InMemoryCredentialRepository,
    InMemoryTotpRepository,
)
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


class TestInMemoryChallengeStore:
    def test_single_use_and_purpose_check(self) -> None:
        store = InMemoryChallengeStore()
        now = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)
        ch = PasskeyChallenge(
            challenge="ch-1",
            purpose="registration",
            rp_id="localhost",
            expires_at=now + timedelta(minutes=5),
            user_id="alice",
        )
        store.store(ch)
        assert store.consume("ch-1", purpose="authentication", now=now) is None
        # Already popped even on purpose mismatch
        assert store.consume("ch-1", purpose="registration", now=now) is None

        store.store(ch)
        consumed = store.consume("ch-1", purpose="registration", now=now)
        assert consumed == ch
        assert store.consume("ch-1", purpose="registration", now=now) is None

    def test_expired_challenge_returns_none(self) -> None:
        store = InMemoryChallengeStore()
        now = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)
        ch = PasskeyChallenge(
            challenge="ch-exp",
            purpose="authentication",
            rp_id="localhost",
            expires_at=now - timedelta(seconds=1),
        )
        store.store(ch)
        assert store.consume("ch-exp", now=now) is None

    def test_concurrent_consume_is_strictly_single_use(self) -> None:
        store = InMemoryChallengeStore()
        now = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)
        ch = PasskeyChallenge(
            challenge="ch-race",
            purpose="authentication",
            rp_id="localhost",
            expires_at=now + timedelta(minutes=5),
        )
        store.store(ch)
        workers = 12
        barrier = Barrier(workers)

        def _try_consume(_: int) -> PasskeyChallenge | None:
            barrier.wait(timeout=5)
            return store.consume("ch-race", purpose="authentication", now=now)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(_try_consume, range(workers)))

        winners = [r for r in results if r is not None]
        winner_count = len(winners)
        assert winner_count == 1
        assert winners[0] == ch


class TestInMemoryCredentialRepository:
    def test_crud_and_clone_detection(self) -> None:
        repo = InMemoryCredentialRepository()
        cred = WebAuthnCredential(
            credential_id="c1",
            user_id="alice",
            public_key=b"pubkey",
            sign_count=0,
        )
        repo.save(cred)
        assert repo.get_by_id("c1") == cred
        assert repo.list_by_user("alice") == [cred]
        assert repo.list_by_user("bob") == []

        # 0 -> 0 is permitted (platform authenticators without counters)
        updated = repo.update_sign_count("c1", 0)
        assert updated.sign_count == 0
        assert updated.last_used_at is not None

        # 0 -> 5 advances counter
        updated = repo.update_sign_count("c1", 5)
        assert updated.sign_count == 5

        # Regressing or equal non-zero counter raises CloneDetectedError
        with pytest.raises(CloneDetectedError):
            repo.update_sign_count("c1", 5)
        with pytest.raises(CloneDetectedError):
            repo.update_sign_count("c1", 3)

        with pytest.raises(CredentialNotFoundError):
            repo.update_sign_count("missing", 1)

        # Owner-scoped delete prevents cross-user revocation
        wrong_owner_deleted = repo.delete("c1", user_id="bob")
        assert wrong_owner_deleted is False
        deleted = repo.delete("c1", user_id="alice")
        assert deleted is True
        second_delete = repo.delete("c1")
        assert second_delete is False


class TestInMemoryTotpRepository:
    def test_enrollment_and_recovery_code_consumption(self) -> None:
        repo = InMemoryTotpRepository()
        enr = TotpEnrollment(
            user_id="alice",
            secret="JBSWY3DPEHPK3PXP",  # pragma: allowlist secret
            issuer="Hexastack",
            account_name="alice@example.com",
        )
        repo.save_enrollment(enr)
        assert repo.get_enrollment("alice") == enr

        updated = repo.update_last_used_step("alice", 42)
        assert updated.last_used_step == 42

        with pytest.raises(InvalidMfaCodeError):
            repo.update_last_used_step("nobody", 1)

        codes = [
            MfaRecoveryCode(user_id="alice", code_hash="h1"),
            MfaRecoveryCode(user_id="alice", code_hash="h2"),
        ]
        repo.save_recovery_codes("alice", codes)
        assert len(repo.list_recovery_codes("alice")) == 2
        assert repo.mark_recovery_code_used("alice", "h1") is True
        assert repo.mark_recovery_code_used("alice", "h1") is False
        assert repo.mark_recovery_code_used("alice", "missing") is False
        assert repo.mark_recovery_code_used("bob", "h2") is False

        assert repo.delete_enrollment("alice") is True
        assert repo.get_enrollment("alice") is None
        assert repo.list_recovery_codes("alice") == []
        assert repo.delete_enrollment("alice") is False
