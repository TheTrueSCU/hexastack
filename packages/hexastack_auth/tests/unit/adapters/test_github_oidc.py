"""Unit and negative-control tests for GitHubActionsOidcAdapter and token fetcher."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from hexastack_auth.adapters.github_oidc import (
    DEFAULT_GITHUB_OIDC_ISSUER,
    GitHubActionsOidcAdapter,
    GitHubActionsOidcClaims,
    fetch_github_actions_oidc_token,
)
from hexastack_auth.domain.exceptions import (
    InvalidTokenError,
    OAuthProviderError,
    TokenExpiredError,
)
from hexastack_auth.domain.models import Identity


def _generate_rsa_pair() -> tuple[rsa.RSAPrivateKey, rsa.RSAPublicKey]:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _make_key_client(public_keys_by_kid: dict[str, Any]) -> Any:
    class _StaticJwkClient:
        def get_jwk_set(self, *, refresh: bool = False) -> None:
            return None

        def get_signing_key_from_jwt(self, token: str) -> SimpleNamespace:
            kid = jwt.get_unverified_header(token).get("kid")
            if kid not in public_keys_by_kid:
                raise jwt.PyJWKClientError(f"Unknown kid: {kid}")
            return SimpleNamespace(key=public_keys_by_kid[kid])

    return _StaticJwkClient()


def _sign_github_jwt(
    private_key: Any,
    *,
    iss: str = DEFAULT_GITHUB_OIDC_ISSUER,
    aud: str = "hexaqueue",
    sub: str = "repo:TheTrueSCU/hexastack:ref:refs/heads/main",
    repository: str | None = "TheTrueSCU/hexastack",
    repository_owner: str = "TheTrueSCU",
    actor_id: str | None = "123456",
    actor: str = "rjdw",
    workflow_ref: str = "TheTrueSCU/hexastack/.github/workflows/ci.yml@refs/heads/main",
    offset_seconds: int = 300,
    kid: str = "gh-kid-1",
) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "iss": iss,
        "aud": aud,
        "sub": sub,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=offset_seconds)).timestamp()),
        "actor": actor,
        "repository_owner": repository_owner,
        "workflow_ref": workflow_ref,
    }
    if repository is not None:
        payload["repository"] = repository
    if actor_id is not None:
        payload["actor_id"] = actor_id
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": kid})


def test_github_oidc_adapter_verifies_valid_token_and_wildcard() -> None:
    """Verify valid RS256 token against exact repo and owner/* wildcard."""
    priv, pub = _generate_rsa_pair()
    token = _sign_github_jwt(priv)
    adapter = GitHubActionsOidcAdapter(
        audience="hexaqueue",
        allowed_repositories=("TheTrueSCU/*",),
        jwk_client=_make_key_client({"gh-kid-1": pub}),
    )

    identity = adapter.verify_token(token)
    assert isinstance(identity, Identity)
    assert identity.user_id == "123456"
    assert identity.tenant_id == "TheTrueSCU"
    assert identity.is_authenticated is True

    claims = adapter.verify_claims(token)
    assert claims == GitHubActionsOidcClaims(
        actor_id="123456",
        actor="rjdw",
        repository="TheTrueSCU/hexastack",
        repository_owner="TheTrueSCU",
        sub="repo:TheTrueSCU/hexastack:ref:refs/heads/main",
        workflow_ref="TheTrueSCU/hexastack/.github/workflows/ci.yml@refs/heads/main",
    )


def test_github_oidc_adapter_fails_closed_when_allowlist_empty() -> None:
    """Fail closed when allowed_repositories is empty."""
    priv, pub = _generate_rsa_pair()
    token = _sign_github_jwt(priv)
    adapter = GitHubActionsOidcAdapter(
        audience="hexaqueue",
        allowed_repositories=(),
        jwk_client=_make_key_client({"gh-kid-1": pub}),
    )
    with pytest.raises(InvalidTokenError, match="No trusted GitHub repositories"):
        adapter.verify_token(token)


@pytest.mark.parametrize(
    ("token_kwargs", "expected_exc", "match"),
    [
        ({"aud": "wrong-aud"}, InvalidTokenError, "Invalid OIDC JWT token"),
        (
            {"iss": "https://evil.example.com"},
            InvalidTokenError,
            "Invalid OIDC JWT token",
        ),
        (
            {"repository": "OtherOrg/hexastack"},
            InvalidTokenError,
            "Untrusted or missing",
        ),
        ({"repository": None}, InvalidTokenError, "Untrusted or missing"),
        ({"actor_id": None}, InvalidTokenError, "actor_id"),
        ({"offset_seconds": -60}, TokenExpiredError, "expired"),
    ],
)
def test_github_oidc_adapter_negative_controls(
    token_kwargs: dict[str, Any],
    expected_exc: type[Exception],
    match: str,
) -> None:
    """Reject wrong-aud, wrong-iss, untrusted/missing repo, missing actor_id, and expired JWTs."""
    priv, pub = _generate_rsa_pair()
    token = _sign_github_jwt(priv, **token_kwargs)
    adapter = GitHubActionsOidcAdapter(
        audience="hexaqueue",
        allowed_repositories=("TheTrueSCU/hexastack",),
        jwk_client=_make_key_client({"gh-kid-1": pub}),
    )
    with pytest.raises(expected_exc, match=match):
        adapter.verify_token(token)


def test_github_oidc_adapter_rejects_forged_signature_and_empty_token() -> None:
    """Reject forged signature from untrusted RSA key and empty token strings."""
    _, trusted_pub = _generate_rsa_pair()
    attacker_priv, _ = _generate_rsa_pair()
    forged_token = _sign_github_jwt(attacker_priv)

    adapter = GitHubActionsOidcAdapter(
        audience="hexaqueue",
        allowed_repositories=("TheTrueSCU/hexastack",),
        jwk_client=_make_key_client({"gh-kid-1": trusted_pub}),
    )
    with pytest.raises(InvalidTokenError):
        adapter.verify_token(forged_token)
    with pytest.raises(InvalidTokenError):
        adapter.verify_token("   ")


@pytest.mark.asyncio
async def test_fetch_github_actions_oidc_token_success_and_ignores_github_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fetch OIDC JWT from ACTIONS_ID_TOKEN_REQUEST_URL without reading GITHUB_TOKEN."""
    monkeypatch.setenv(
        "ACTIONS_ID_TOKEN_REQUEST_URL", "https://oidc.example/token?sig=abc"
    )
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "req-secret-token")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_must_never_be_used")

    mock_response = MagicMock(status_code=200)
    mock_response.json.return_value = {"value": "signed.oidc.jwt"}
    mock_client = MagicMock()
    mock_client.get = AsyncMock(return_value=mock_response)

    token = await fetch_github_actions_oidc_token(
        audience="hexaqueue",
        require_oidc=True,
        http_client=mock_client,
    )
    assert token == "signed.oidc.jwt"
    call_args = mock_client.get.call_args
    assert call_args.args[0] == "https://oidc.example/token?sig=abc&audience=hexaqueue"
    assert call_args.kwargs["headers"]["Authorization"] == "Bearer req-secret-token"


@pytest.mark.asyncio
async def test_fetch_github_actions_oidc_token_missing_env_and_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Return None when optional and missing, or raise OAuthProviderError when required/failing."""
    monkeypatch.delenv("ACTIONS_ID_TOKEN_REQUEST_URL", raising=False)
    monkeypatch.delenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", raising=False)

    assert await fetch_github_actions_oidc_token(audience="hexaqueue") is None
    with pytest.raises(OAuthProviderError):
        await fetch_github_actions_oidc_token(audience="hexaqueue", require_oidc=True)
    with pytest.raises(ValueError):
        await fetch_github_actions_oidc_token(audience="   ")

    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_URL", "https://oidc.example/token")
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "req-secret-token")
    err_client = MagicMock()
    err_client.get = AsyncMock(
        return_value=MagicMock(status_code=403, text="Forbidden")
    )
    with pytest.raises(OAuthProviderError, match="HTTP 403"):
        await fetch_github_actions_oidc_token(
            audience="hexaqueue", http_client=err_client
        )

    empty_client = MagicMock()
    ok_empty = MagicMock(status_code=200)
    ok_empty.json.return_value = {"value": "  "}
    empty_client.get = AsyncMock(return_value=ok_empty)
    with pytest.raises(OAuthProviderError, match="non-empty 'value'"):
        await fetch_github_actions_oidc_token(
            audience="hexaqueue", http_client=empty_client
        )
