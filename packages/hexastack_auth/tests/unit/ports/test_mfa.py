"""Unit tests verifying abstract MFA port contracts cannot be instantiated directly."""

from __future__ import annotations

import pytest

from hexastack_auth.ports.mfa import (
    ChallengeStorePort,
    CredentialRepositoryPort,
    PasskeyPort,
    TotpPort,
    TotpRepositoryPort,
)


@pytest.mark.parametrize(
    "port_cls",
    [
        ChallengeStorePort,
        CredentialRepositoryPort,
        PasskeyPort,
        TotpPort,
        TotpRepositoryPort,
    ],
)
def test_ports_are_abstract(port_cls: type[object]) -> None:
    with pytest.raises(TypeError):
        port_cls()  # type: ignore[call-arg]
