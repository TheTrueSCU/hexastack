"""GitHub Actions OIDC JWT acquisition and claim verification adapter.

Notes/Architectural Intent:
    Generalizes GitHub Actions OIDC ID-token verification (``RS256`` via GitHub's
    JWKS) and client-side token acquisition from ``ACTIONS_ID_TOKEN_REQUEST_URL``
    into ``hexastack-auth`` so downstream services (e.g. ``hexaqueue``,
    ``hexaflow``, ``hexaqual``) share a single fail-closed implementation.
    Never reads or forwards ``GITHUB_TOKEN`` or unverified actor environment
    variables as identity claims.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field

from hexastack_auth.adapters.oidc import JwksOidcSecurityAdapter, _require_httpx
from hexastack_auth.domain.exceptions import InvalidTokenError, OAuthProviderError
from hexastack_auth.domain.models import Identity

DEFAULT_GITHUB_OIDC_ISSUER = "https://token.actions.githubusercontent.com"
DEFAULT_GITHUB_OIDC_JWKS_URL = (
    "https://token.actions.githubusercontent.com/.well-known/jwks"
)


class GitHubActionsOidcClaims(BaseModel):
    """Validated claims extracted from a GitHub Actions OIDC ID token.

    Notes/Architectural Intent:
        Provides a strongly typed projection of GitHub-specific OIDC claims
        alongside ``Identity`` reconstruction for downstream authorization.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    actor_id: str = Field(min_length=1, description="Immutable GitHub numeric actor ID")
    actor: str = Field(default="", description="GitHub actor login")
    repository: str = Field(min_length=1, description="GitHub owner/repo slug")
    repository_owner: str = Field(default="", description="GitHub repository owner")
    sub: str = Field(min_length=1, description="OIDC subject claim")
    workflow_ref: str = Field(default="", description="GitHub workflow ref claim")


def _is_repo_allowed(repo: str, allowed_repos: Sequence[str]) -> bool:
    """Return True when ``repo`` matches an explicit entry or ``owner/*`` wildcard."""
    norm_repo = repo.strip().casefold()
    if "/" not in norm_repo:
        return False
    repo_owner = norm_repo.split("/", 1)[0]
    for pattern in allowed_repos:
        norm_pattern = pattern.strip().casefold()
        if not norm_pattern:
            continue
        if norm_pattern == norm_repo:
            return True
        if norm_pattern.endswith("/*") and norm_pattern[:-2] == repo_owner:
            return True
    return False


class GitHubActionsOidcAdapter(JwksOidcSecurityAdapter):
    """Verifies GitHub Actions OIDC ID tokens using RS256 JWKS and strict claim checks.

    Notes/Architectural Intent:
        Extends ``JwksOidcSecurityAdapter`` to enforce GitHub Actions' issuer,
        ``RS256`` signature, non-empty ``allowed_repositories`` allowlist
        (failing closed when empty), and required ``actor_id`` claim.
    """

    def __init__(
        self,
        *,
        audience: str | tuple[str, ...],
        allowed_repositories: Sequence[str] = (),
        issuer: str = DEFAULT_GITHUB_OIDC_ISSUER,
        jwks_uri: str = DEFAULT_GITHUB_OIDC_JWKS_URL,
        jwks_cache_ttl_seconds: int = 300,
        jwks_timeout_seconds: float = 5.0,
        leeway_seconds: int = 0,
        jwk_client: Any | None = None,
    ) -> None:
        """Initialize ``GitHubActionsOidcAdapter``.

        Args:
            audience: Expected OIDC ``aud`` claim (string or tuple of strings).
            allowed_repositories: Trusted ``owner/repo`` or ``owner/*`` patterns.
                Verification fails closed if this sequence is empty.
            issuer: Expected OIDC ``iss`` claim (defaults to GitHub Actions OIDC).
            jwks_uri: JWKS endpoint URL (defaults to GitHub Actions JWKS).
            jwks_cache_ttl_seconds: JWKS cache lifespan in seconds.
            jwks_timeout_seconds: HTTP timeout for fetching JWKS keys.
            leeway_seconds: Clock-skew leeway in seconds for ``exp`` validation.
            jwk_client: Optional custom JWK client for hermetic unit testing.

        Raises:
            ValueError: If ``jwks_uri`` or ``audience`` is invalid.
        """
        super().__init__(
            jwks_uri=jwks_uri,
            issuer=issuer.strip().rstrip("/"),
            audience=audience,
            allowed_algorithms=("RS256",),
            require_access_token_typ=False,
            reject_id_tokens=False,
            jwks_cache_ttl_seconds=jwks_cache_ttl_seconds,
            jwks_timeout_seconds=jwks_timeout_seconds,
            leeway_seconds=leeway_seconds,
            jwk_client=jwk_client,
        )
        self.allowed_repositories: tuple[str, ...] = tuple(
            r.strip().casefold() for r in allowed_repositories if r and r.strip()
        )

    def verify_token(self, token: str) -> Identity:
        """Verify a GitHub Actions OIDC JWT and reconstruct an ``Identity``.

        Args:
            token: Raw compact OIDC JWT string.

        Returns:
            Verified ``Identity`` with ``user_id`` set to ``actor_id``,
            ``tenant_id`` set to ``repository_owner`` (if present), and raw
            verified claims attached.

        Raises:
            InvalidTokenError: If ``allowed_repositories`` is empty, signature/
                ``iss``/``aud``/``sub`` fails, or ``repository``/``actor_id``
                claims are missing or untrusted.
            TokenExpiredError: If the token has expired past allowed leeway.
            AuthError: If unexpected verification errors occur.
        """
        if not self.allowed_repositories:
            raise InvalidTokenError(
                "No trusted GitHub repositories configured for OIDC verification."
            )

        _, claims = self._decode_and_verify_claims(
            token, audience=self._policy.audience
        )
        repository = str(claims.get("repository") or "").strip()
        if not repository or not _is_repo_allowed(
            repository, self.allowed_repositories
        ):
            raise InvalidTokenError(
                f"Untrusted or missing GitHub OIDC repository claim: {repository!r}"
            )

        actor_id = str(claims.get("actor_id") or "").strip()
        if not actor_id:
            raise InvalidTokenError("Missing required GitHub OIDC 'actor_id' claim.")

        repo_owner = str(claims.get("repository_owner") or "").strip() or None
        return Identity(
            user_id=actor_id,
            tenant_id=repo_owner,
            claims=dict(claims),
            is_authenticated=True,
        )

    def verify_claims(self, token: str) -> GitHubActionsOidcClaims:
        """Verify a GitHub Actions OIDC JWT and return typed claims.

        Args:
            token: Raw compact OIDC JWT string.

        Returns:
            ``GitHubActionsOidcClaims`` populated from verified JWT claims.

        Raises:
            InvalidTokenError: If token or claim verification fails.
            TokenExpiredError: If the token has expired.
            AuthError: If unexpected verification errors occur.
        """
        identity = self.verify_token(token)
        claims = identity.claims
        return GitHubActionsOidcClaims(
            actor_id=identity.user_id,
            actor=str(claims.get("actor") or "").strip(),
            repository=str(claims.get("repository") or "").strip(),
            repository_owner=str(claims.get("repository_owner") or "").strip(),
            sub=str(claims.get("sub") or "").strip(),
            workflow_ref=str(claims.get("workflow_ref") or "").strip(),
        )


async def fetch_github_actions_oidc_token(
    *,
    audience: str,
    require_oidc: bool = False,
    timeout_seconds: float = 10.0,
    http_client: Any | None = None,
) -> str | None:
    """Fetch a GitHub Actions OIDC JWT from the Actions runtime environment.

    Args:
        audience: Target OIDC ``aud`` claim requested from GitHub Actions.
        require_oidc: If True, raise ``OAuthProviderError`` when
            ``ACTIONS_ID_TOKEN_REQUEST_URL`` or
            ``ACTIONS_ID_TOKEN_REQUEST_TOKEN`` is unset.
        timeout_seconds: HTTP request timeout in seconds.
        http_client: Optional async ``httpx.AsyncClient``-compatible client for
            hermetic unit testing.

    Returns:
        Signed OIDC JWT string, or ``None`` if OIDC runtime variables are absent
        and ``require_oidc`` is False.

    Raises:
        ValueError: If ``audience`` is blank.
        OAuthProviderError: If ``require_oidc`` is True and OIDC env vars are
            missing, or if the OIDC token request fails or returns invalid JSON.

    Notes/Architectural Intent:
        Only reads ``ACTIONS_ID_TOKEN_REQUEST_URL`` and
        ``ACTIONS_ID_TOKEN_REQUEST_TOKEN``. Never reads or forwards
        ``GITHUB_TOKEN`` or unverified actor environment variables.
    """
    clean_audience = audience.strip()
    if not clean_audience:
        raise ValueError("GitHub Actions OIDC 'audience' cannot be empty.")

    request_url = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL", "").strip()
    request_token = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "").strip()
    if not request_url or not request_token:
        if require_oidc:
            raise OAuthProviderError(
                "github_oidc",
                "GitHub Actions OIDC token is required, but "
                "ACTIONS_ID_TOKEN_REQUEST_URL or ACTIONS_ID_TOKEN_REQUEST_TOKEN is unset.",
            )
        return None

    separator = "&" if "?" in request_url else "?"
    target_url = f"{request_url}{separator}audience={quote(clean_audience, safe='')}"
    headers = {
        "Authorization": f"Bearer {request_token}",
        "Accept": "application/json",
    }

    httpx = _require_httpx()
    try:
        if http_client is not None:
            resp = await http_client.get(
                target_url, headers=headers, timeout=timeout_seconds
            )
        else:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                resp = await client.get(target_url, headers=headers)
    except Exception as exc:
        raise OAuthProviderError(
            "github_oidc", f"Failed to fetch GitHub Actions OIDC JWT: {exc}"
        ) from exc

    if resp.status_code != 200:
        raise OAuthProviderError(
            "github_oidc",
            f"GitHub Actions OIDC request failed: HTTP {resp.status_code} - {getattr(resp, 'text', '')}",
        )

    try:
        payload = resp.json()
    except Exception as exc:
        raise OAuthProviderError(
            "github_oidc", f"GitHub Actions OIDC response was not valid JSON: {exc}"
        ) from exc

    token = (
        str(payload.get("value") or "").strip() if isinstance(payload, Mapping) else ""
    )
    if not token:
        raise OAuthProviderError(
            "github_oidc",
            "GitHub Actions OIDC response did not contain a non-empty 'value' token.",
        )
    return token


__all__ = [
    "DEFAULT_GITHUB_OIDC_ISSUER",
    "DEFAULT_GITHUB_OIDC_JWKS_URL",
    "fetch_github_actions_oidc_token",
    "GitHubActionsOidcAdapter",
    "GitHubActionsOidcClaims",
]
