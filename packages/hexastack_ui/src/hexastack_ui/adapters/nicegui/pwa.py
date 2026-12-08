"""Opt-in Progressive Web App (PWA) helpers for NiceGUI/FastAPI applications.

Notes/Architectural Intent:
    Provides ``mount_pwa_assets``, ``build_web_manifest``, and
    ``render_pwa_head_tags`` so Hexastack-based NiceGUI/FastAPI web UIs
    can be installed as standalone PWAs with a strict network-only
    pass-through service worker that never caches auth-gated HTML,
    WebSockets, or SSE streams.
"""

from __future__ import annotations

import html
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from hexastack_ui.adapters.nicegui.page import (
    check_nicegui_installed,
    resolve_static_dir,
)

ui: Any = None

_DEFAULT_SW_SOURCE = """\
self.addEventListener("install", () => {
    self.skipWaiting();
});
self.addEventListener("activate", (event) => {
    event.waitUntil(self.clients.claim());
});
self.addEventListener("fetch", (event) => {
    event.respondWith(fetch(event.request));
});
"""


def _resolve_ui(ui_mod: Any = None) -> Any:
    """Resolve the active NiceGUI ``ui`` module lazily or via test override."""
    if ui_mod is not None:
        return ui_mod
    if ui is not None:
        return ui
    check_nicegui_installed()
    from nicegui import ui as nicegui_ui

    return nicegui_ui


def _load_sw_source() -> str:
    """Load the pass-through ``sw.js`` asset from the package static directory."""
    static_dir = resolve_static_dir()
    if static_dir is not None:
        sw_file: Path = static_dir / "sw.js"
        if sw_file.is_file():
            return sw_file.read_text(encoding="utf-8")
    return _DEFAULT_SW_SOURCE


def build_web_manifest(
    *,
    name: str = "Hexastack UI",
    short_name: str | None = None,
    start_url: str = "/",
    scope: str = "/",
    display: str = "standalone",
    theme_color: str = "#0f172a",
    background_color: str = "#020617",
    description: str | None = None,
    icon_url: str | None = None,
    icons: Sequence[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Build a W3C Web App Manifest dictionary.

    Args:
        name: Full application name shown during install prompts.
        short_name: Compact name for home-screen icon labels (defaults to ``name``).
        start_url: Launch URL when opened from the home screen.
        scope: Navigation scope controlled by the PWA.
        display: Display mode (e.g. ``"standalone"``).
        theme_color: Browser/OS title-bar theme color hex string.
        background_color: Splash screen background color hex string.
        description: Optional application summary.
        icon_url: Convenience single PNG icon URL used when ``icons`` is omitted.
        icons: Explicit list of W3C manifest icon descriptors.

    Returns:
        JSON-serializable Web App Manifest dictionary.

    Raises:
        None.

    Notes/Architectural Intent:
        Produces a deterministic manifest payload suitable for serving at
        ``/manifest.webmanifest`` with ``application/manifest+json``.
    """
    resolved_icons: list[dict[str, str]]
    if icons is not None:
        resolved_icons = [dict(item) for item in icons]
    elif icon_url:
        resolved_icons = [
            {
                "src": icon_url,
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": icon_url,
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any",
            },
        ]
    else:
        resolved_icons = []

    manifest: dict[str, Any] = {
        "name": name,
        "short_name": short_name or name,
        "start_url": start_url,
        "scope": scope,
        "display": display,
        "theme_color": theme_color,
        "background_color": background_color,
        "icons": resolved_icons,
    }
    if description:
        manifest["description"] = description
    return manifest


def mount_pwa_assets(
    app: Any,
    *,
    name: str = "Hexastack UI",
    short_name: str | None = None,
    start_url: str = "/",
    scope: str = "/",
    display: str = "standalone",
    theme_color: str = "#0f172a",
    background_color: str = "#020617",
    description: str | None = None,
    icon_url: str | None = None,
    icons: Sequence[dict[str, str]] | None = None,
    manifest_path: str = "/manifest.webmanifest",
    sw_path: str = "/sw.js",
) -> dict[str, Any]:
    """Mount ``manifest.webmanifest`` and pass-through ``sw.js`` routes on FastAPI.

    Args:
        app: Target FastAPI or Starlette application instance.
        name: Full application name for the Web App Manifest.
        short_name: Compact application name for home-screen icons.
        start_url: Launch URL when opened as a standalone PWA.
        scope: Service worker and PWA navigation scope.
        display: Display mode (default ``"standalone"``).
        theme_color: Theme color hex string.
        background_color: Splash background color hex string.
        description: Optional application description.
        icon_url: Optional single PNG icon URL.
        icons: Optional explicit W3C icon descriptor list.
        manifest_path: Route path for the manifest (default ``"/manifest.webmanifest"``).
        sw_path: Route path for the service worker (default ``"/sw.js"``).

    Returns:
        The generated Web App Manifest dictionary.

    Raises:
        ImportError: If FastAPI/Starlette response classes are unavailable.

    Notes/Architectural Intent:
        Serves ``sw.js`` with ``Cache-Control: no-cache`` and
        ``Service-Worker-Allowed`` so browsers always validate updates and
        allow scoping from subpaths when needed.
    """
    from starlette.responses import JSONResponse, Response

    manifest = build_web_manifest(
        name=name,
        short_name=short_name,
        start_url=start_url,
        scope=scope,
        display=display,
        theme_color=theme_color,
        background_color=background_color,
        description=description,
        icon_url=icon_url,
        icons=icons,
    )
    sw_source = _load_sw_source()

    @app.get(manifest_path, include_in_schema=False)
    async def _pwa_manifest() -> JSONResponse:
        return JSONResponse(
            content=manifest,
            media_type="application/manifest+json",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get(sw_path, include_in_schema=False)
    async def _pwa_service_worker() -> Response:
        return Response(
            content=sw_source,
            media_type="application/javascript",
            headers={
                "Cache-Control": "no-cache",
                "Service-Worker-Allowed": scope,
            },
        )

    return manifest


def render_pwa_head_tags(
    *,
    manifest_path: str = "/manifest.webmanifest",
    sw_path: str = "/sw.js",
    scope: str = "/",
    theme_color: str = "#0f172a",
    apple_touch_icon: str | None = None,
    apple_mobile_web_app_title: str | None = None,
    shared: bool = False,
    ui_mod: Any = None,
) -> None:
    """Inject PWA manifest, Apple touch meta tags, and SW registration into NiceGUI.

    Args:
        manifest_path: URL path to ``manifest.webmanifest``.
        sw_path: URL path to ``sw.js``.
        scope: Service worker registration scope.
        theme_color: Theme color hex string.
        apple_touch_icon: Optional URL for ``<link rel="apple-touch-icon">``.
        apple_mobile_web_app_title: Optional iOS home-screen title.
        shared: When ``True``, registers head HTML globally via ``shared=True``.
        ui_mod: Optional NiceGUI ``ui`` module or test stub.

    Returns:
        None.

    Raises:
        MissingDependencyError: If NiceGUI is not installed and ``ui_mod`` is omitted.

    Notes/Architectural Intent:
        Escapes all HTML attribute values and JSON-encodes JS registration
        arguments to prevent XSS when values come from environment overrides.
    """
    active_ui = _resolve_ui(ui_mod)
    escaped_manifest = html.escape(manifest_path, quote=True)
    escaped_theme = html.escape(theme_color, quote=True)

    tags = [
        f'<link rel="manifest" href="{escaped_manifest}">',
        f'<meta name="theme-color" content="{escaped_theme}">',
        '<meta name="apple-mobile-web-app-capable" content="yes">',
        '<meta name="mobile-web-app-capable" content="yes">',
    ]
    if apple_touch_icon:
        escaped_icon = html.escape(apple_touch_icon, quote=True)
        tags.append(f'<link rel="apple-touch-icon" href="{escaped_icon}">')
    if apple_mobile_web_app_title:
        escaped_title = html.escape(apple_mobile_web_app_title, quote=True)
        tags.append(
            f'<meta name="apple-mobile-web-app-title" content="{escaped_title}">'
        )

    sw_js_arg = json.dumps(sw_path)
    scope_js_arg = json.dumps(scope)
    tags.append(
        "<script>"
        "if ('serviceWorker' in navigator) {"
        "window.addEventListener('load', () => {"
        f"navigator.serviceWorker.register({sw_js_arg}, {{ scope: {scope_js_arg} }}).catch(() => {{}});"
        "});"
        "}"
        "</script>"
    )

    head_html = "\n".join(tags)
    if shared:
        active_ui.add_head_html(head_html, shared=True)
    else:
        active_ui.add_head_html(head_html)


__all__ = [
    "build_web_manifest",
    "mount_pwa_assets",
    "render_pwa_head_tags",
]
