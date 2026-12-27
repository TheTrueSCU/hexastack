"""Zensical and static documentation mounting adapter for FastAPI.

Notes/Architectural Intent:
    Provides a declarative helper to serve pre-built Zensical or static HTML documentation
    directly alongside FastAPI API routes:
    1. Supports configurable mount paths (e.g. `/guide`, `/docs-site`, `/handbook`) to avoid
       conflicts with FastAPI's native OpenAPI Swagger UI (`/docs`) and ReDoc (`/redoc`).
    2. Allows custom fallback and index.html serving with static directory validation.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.routing import Route

from hexastack_core.domain.exceptions import HexastackError
from hexastack_fastapi.domain.config import ApiDocsMode


class DocumentationNotFoundError(HexastackError):
    """Raised when configured documentation directory does not exist."""


def mount_zensical_docs(
    app: FastAPI,
    path: str = "/guide",
    site_dir: str | Path = "site",
    name: str = "zensical-docs",
    html: bool = True,
) -> None:
    """Mount a pre-built Zensical static documentation site onto a FastAPI application.

    Notes/Architectural Intent:
        FastAPI defaults OpenAPI Swagger UI to `/docs` and ReDoc to `/redoc`.
        Mounting Zensical under a configurable path (defaulting to `/guide`) enables
        teams to serve complete developer guides, architecture diagrams, and tutorials
        from the exact same microservice process without routing collisions.

    Args:
        app: Target FastAPI application.
        path: URL prefix where documentation will be served (e.g. "/guide" or "/manual").
        site_dir: Path to directory containing built HTML files (typically "site" from `zensical build`).
        name: Internal ASGI mount name.
        html: Enable HTML mode (auto-resolving directory paths to index.html).

    Raises:
        DocumentationNotFoundError: If site_dir does not exist and is required.
    """
    resolved_dir = Path(site_dir).resolve()

    if not resolved_dir.exists():
        if os.environ.get("ENVIRONMENT", "").lower() in ("prod", "production"):
            raise DocumentationNotFoundError(
                f"Zensical documentation directory '{resolved_dir}' not found. "
                f"Run 'zensical build' before launching the production server."
            )
        # In development/test mode, create the directory if missing to allow graceful startup
        resolved_dir.mkdir(parents=True, exist_ok=True)
        index_file = resolved_dir / "index.html"
        if not index_file.exists():
            index_file.write_text(
                "<!DOCTYPE html><html><body><h1>Documentation building...</h1>"
                "<p>Run <code>zensical build</code> to compile docs.</p></body></html>",
                encoding="utf-8",
            )

    normalized_path = "/" + path.strip("/")
    app.mount(
        normalized_path,
        StaticFiles(directory=str(resolved_dir), html=html),
        name=name,
    )


def resolve_api_docs_urls(
    mode: ApiDocsMode | str = ApiDocsMode.PUBLIC,
    *,
    docs_url: str | None = "/docs",
    redoc_url: str | None = "/redoc",
    openapi_url: str | None = "/openapi.json",
) -> tuple[str | None, str | None, str | None]:
    """Resolve FastAPI constructor URLs for the requested documentation exposure mode.

    Args:
        mode: Desired ``ApiDocsMode`` (``public``, ``auth``, or ``disabled``).
        docs_url: Configured Swagger UI path.
        redoc_url: Configured ReDoc path.
        openapi_url: Configured OpenAPI JSON schema path.

    Returns:
        Tuple of ``(docs_url, redoc_url, openapi_url)`` to pass to ``FastAPI(...)``.
        Returns ``(None, None, None)`` for both ``auth`` and ``disabled`` so
        unauthenticated built-in routes are never mounted.

    Raises:
        ValueError: If ``mode`` is not a valid ``ApiDocsMode``.

    Notes/Architectural Intent:
        Separating constructor URL resolution from route registration guarantees
        zero window where public ``/openapi.json`` routes exist on the app.
    """
    resolved_mode = ApiDocsMode(mode)
    if resolved_mode is ApiDocsMode.PUBLIC:
        return docs_url, redoc_url, openapi_url
    return None, None, None


def _strip_doc_routes(app: FastAPI, paths: tuple[str | None, ...]) -> None:
    """Remove any existing FastAPI routes matching the supplied documentation paths."""
    target_paths = {p for p in paths if p}
    if not target_paths:
        return
    app.router.routes[:] = [
        route
        for route in app.router.routes
        if not (isinstance(route, Route) and route.path in target_paths)
    ]


def configure_api_docs(
    app: FastAPI,
    *,
    mode: ApiDocsMode | str = ApiDocsMode.PUBLIC,
    auth_dependency: Callable[..., Any] | None = None,
    docs_url: str | None = "/docs",
    redoc_url: str | None = "/redoc",
    openapi_url: str | None = "/openapi.json",
) -> None:
    """Configure exposure of FastAPI's OpenAPI, Swagger UI, and ReDoc endpoints.

    Args:
        app: Target FastAPI application.
        mode: Exposure mode (``public``, ``auth``, or ``disabled``).
        auth_dependency: FastAPI dependency callable enforced on all docs routes
            when ``mode == 'auth'``. Required in ``auth`` mode (fails closed).
        docs_url: Swagger UI path (``None`` skips mounting Swagger UI).
        redoc_url: ReDoc path (``None`` skips mounting ReDoc).
        openapi_url: OpenAPI schema JSON path (required for Swagger/ReDoc in ``auth`` mode).

    Raises:
        ValueError: If ``mode`` is invalid or ``mode == 'auth'`` without ``auth_dependency``.

    Notes/Architectural Intent:
        Can be called both from ``create_fastapi_app()`` and directly on any
        existing ``FastAPI`` instance (such as a separate dashboard app) so each
        service chooses its own exposure posture independently.
    """
    resolved_mode = ApiDocsMode(mode)
    if resolved_mode is ApiDocsMode.PUBLIC:
        return

    _strip_doc_routes(app, (docs_url, redoc_url, openapi_url))
    app.docs_url = None
    app.redoc_url = None
    app.openapi_url = None

    if resolved_mode is ApiDocsMode.DISABLED:
        return

    if auth_dependency is None:
        msg = "auth_dependency must be provided when api_docs_mode='auth' (failing closed)."
        raise ValueError(msg)

    deps = [Depends(auth_dependency)]
    effective_openapi = openapi_url or "/openapi.json"

    if openapi_url is not None:

        @app.get(openapi_url, include_in_schema=False, dependencies=deps)
        async def _protected_openapi() -> JSONResponse:
            return JSONResponse(content=app.openapi())

    if docs_url is not None:

        @app.get(docs_url, include_in_schema=False, dependencies=deps)
        async def _protected_swagger_ui() -> HTMLResponse:
            return get_swagger_ui_html(
                openapi_url=effective_openapi,
                title=f"{app.title} - Swagger UI",
            )

    if redoc_url is not None:

        @app.get(redoc_url, include_in_schema=False, dependencies=deps)
        async def _protected_redoc() -> HTMLResponse:
            return get_redoc_html(
                openapi_url=effective_openapi,
                title=f"{app.title} - ReDoc",
            )


__all__ = [
    "configure_api_docs",
    "DocumentationNotFoundError",
    "mount_zensical_docs",
    "resolve_api_docs_urls",
]
