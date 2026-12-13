"""Opt-in Progressive Web App (PWA) helpers for NiceGUI/FastAPI applications.

Notes/Architectural Intent:
    Provides ``mount_pwa_assets``, ``build_web_manifest``, and
    ``render_pwa_head_tags`` so Hexastack-based NiceGUI/FastAPI web UIs
    can be installed as standalone PWAs with a strict network-only
    pass-through service worker that never caches auth-gated HTML,
    WebSockets, or SSE streams.
"""

from __future__ import annotations

import hashlib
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


_OFFLINE_CACHE_PREFIX = "hexastack-offline-"
_DEFAULT_GATEWAY_ERROR_STATUSES = (502, 503, 504)


def _load_static_text(filename: str) -> str:
    """Load a UTF-8 static asset file from the package static directory."""
    static_dir = resolve_static_dir()
    if static_dir is not None:
        asset_file: Path = static_dir / filename
        if asset_file.is_file():
            return asset_file.read_text(encoding="utf-8")
    return ""


def _render_offline_sw_source(
    *,
    offline_path: str,
    cache_name: str,
    gateway_error_fallback: bool,
) -> str:
    """Populate the ``sw_offline.js`` template with validated JSON literals.

    Notes/Architectural Intent:
        Loads service worker logic from ``static/sw_offline.js`` so JS remains
        in its own lintable file. Only the dedicated offline fallback HTML
        document is pre-cached during ``install``; auth-gated HTML, API
        responses, WebSockets, and SSE streams remain strictly uncached.
    """
    template = _load_static_text("sw_offline.js")
    if not template:
        return _load_sw_source()
    gateway_statuses = (
        list(_DEFAULT_GATEWAY_ERROR_STATUSES) if gateway_error_fallback else []
    )
    return (
        template.replace('"__CACHE_NAME__"', json.dumps(cache_name))
        .replace('"__CACHE_PREFIX__"', json.dumps(_OFFLINE_CACHE_PREFIX))
        .replace('"__OFFLINE_URL__"', json.dumps(offline_path))
        .replace("__GATEWAY_ERROR_STATUSES__", json.dumps(gateway_statuses))
    )


def render_offline_fallback_html(
    *,
    title: str = "Connection lost",
    message: str = (
        "The server is currently unreachable. "
        "Check your network or VPN connection and try again."
    ),
    retry_label: str = "Retry connection",
    icon_url: str | None = None,
    theme_color: str = "#0f172a",
    background_color: str = "#020617",
    accent_color: str = "#1d4ed8",
    auto_retry_seconds: int | None = 15,
    app_name: str | None = None,
) -> str:
    """Render a self-contained, accessible HTML offline/unreachable fallback screen.

    Args:
        title: Primary heading displayed when the server cannot be reached.
        message: Operator-facing explanation and remediation hint.
        retry_label: Accessible label for the manual retry button.
        icon_url: Optional decorative icon URL shown above the heading.
        theme_color: Card surface / browser theme color hex string.
        background_color: Page backdrop color hex string.
        accent_color: Primary retry button background color hex string.
        auto_retry_seconds: Optional interval in seconds for lightweight
            background reachability checks. Set to ``None`` or ``<= 0`` to
            disable automatic polling.
        app_name: Optional application name used in the document ``<title>``.

    Returns:
        Self-contained HTML document string requiring zero external assets.

    Raises:
        None.

    Notes/Architectural Intent:
        Produces a WCAG 2.1 AA compliant, mobile-responsive fallback page with
        escaped text interpolation, keyboard focus styles, and a polite live
        region for reachability updates. Client behavior is loaded from
        ``static/offline_fallback.js`` and inlined so the page renders and
        retries reliably while completely offline.
    """
    escaped_title = html.escape(title, quote=True)
    escaped_message = html.escape(message, quote=True)
    escaped_retry = html.escape(retry_label, quote=True)
    page_title = f"{app_name} — {title}" if app_name else title
    escaped_page_title = html.escape(page_title, quote=True)
    escaped_theme = html.escape(theme_color, quote=True)
    escaped_bg = html.escape(background_color, quote=True)
    escaped_accent = html.escape(accent_color, quote=True)

    icon_markup = ""
    if icon_url:
        escaped_icon = html.escape(icon_url, quote=True)
        icon_markup = (
            f'<img class="icon" src="{escaped_icon}" alt="" '
            'width="64" height="64" decoding="async" '
            'onerror="this.hidden=true">'
        )

    retry_seconds = (
        int(auto_retry_seconds)
        if auto_retry_seconds is not None and auto_retry_seconds > 0
        else 0
    )
    retry_interval_ms = retry_seconds * 1000
    poll_status_html = (
        f'<p id="status" class="status" role="status" aria-live="polite">'
        f"Automatic check every {retry_seconds}s."
        "</p>"
        if retry_seconds > 0
        else '<p id="status" class="status" role="status" aria-live="polite"></p>'
    )
    fallback_script = _load_static_text("offline_fallback.js")
    script_markup = f"<script>\n{fallback_script}\n</script>" if fallback_script else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="{escaped_theme}">
<title>{escaped_page_title}</title>
<style>
  *, *::before, *::after {{ box-sizing: border-box; }}
  html, body {{
    margin: 0;
    padding: 0;
    min-height: 100%;
    background: {escaped_bg};
    color: #f8fafc;
    font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    line-height: 1.5;
  }}
  body {{
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 1.5rem;
  }}
  main {{
    width: 100%;
    max-width: 28rem;
    background: {escaped_theme};
    border: 1px solid #334155;
    border-radius: 1rem;
    padding: 2rem 1.75rem;
    text-align: center;
    box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.35);
  }}
  .icon {{
    display: block;
    margin: 0 auto 1.25rem;
    width: 4rem;
    height: 4rem;
    object-fit: contain;
    border-radius: 0.75rem;
  }}
  h1 {{
    margin: 0 0 0.75rem;
    font-size: 1.5rem;
    font-weight: 700;
    color: #f8fafc;
  }}
  .message {{
    margin: 0 0 1.5rem;
    font-size: 0.95rem;
    color: #cbd5e1;
  }}
  button {{
    appearance: none;
    border: 1px solid transparent;
    border-radius: 0.5rem;
    background: {escaped_accent};
    color: #ffffff;
    font-size: 0.95rem;
    font-weight: 600;
    padding: 0.75rem 1.5rem;
    cursor: pointer;
    min-height: 2.75rem;
    width: 100%;
    transition: filter 120ms ease;
  }}
  button:hover {{ filter: brightness(1.1); }}
  button:focus-visible {{
    outline: 3px solid #93c5fd;
    outline-offset: 2px;
  }}
  .status {{
    margin: 1rem 0 0;
    min-height: 1.25rem;
    font-size: 0.85rem;
    color: #94a3b8;
  }}
</style>
</head>
<body data-interval-ms="{retry_interval_ms}">
  <main aria-labelledby="offline-title">
    {icon_markup}
    <h1 id="offline-title">{escaped_title}</h1>
    <p class="message">{escaped_message}</p>
    <button id="retry-btn" type="button">{escaped_retry}</button>
    {poll_status_html}
  </main>
  {script_markup}
</body>
</html>
"""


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
    offline_path: str | None = None,
    offline_title: str = "Connection lost",
    offline_message: str = (
        "The server is currently unreachable. "
        "Check your network or VPN connection and try again."
    ),
    offline_retry_label: str = "Retry connection",
    offline_icon_url: str | None = None,
    offline_theme_color: str | None = None,
    offline_background_color: str | None = None,
    offline_accent_color: str = "#1d4ed8",
    offline_auto_retry_seconds: int | None = 15,
    offline_html: str | None = None,
    offline_gateway_error_fallback: bool = True,
    offline_cache_name: str | None = None,
) -> dict[str, Any]:
    """Mount ``manifest.webmanifest``, ``sw.js``, and optional offline fallback routes.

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
        offline_path: Optional route path (e.g. ``"/offline.html"``) enabling a
            pre-cached static offline/unreachable fallback screen. When ``None``
            (default), serves the strict network-only pass-through service worker.
        offline_title: Heading for the default offline fallback screen.
        offline_message: Body message for the default offline fallback screen.
        offline_retry_label: Button label for the manual retry action.
        offline_icon_url: Optional icon URL for the offline screen (defaults to
            ``icon_url``).
        offline_theme_color: Optional card/theme color override for the offline
            screen (defaults to ``theme_color``).
        offline_background_color: Optional backdrop color override for the
            offline screen (defaults to ``background_color``).
        offline_accent_color: Primary retry button color hex string.
        offline_auto_retry_seconds: Optional interval in seconds for background
            reachability checks on the offline screen.
        offline_html: Optional complete custom HTML document to serve verbatim
            instead of the default template.
        offline_gateway_error_fallback: When ``True`` (default) and
            ``offline_path`` is set, serves the fallback screen for ``502``,
            ``503``, and ``504`` navigation responses as well as network errors.
        offline_cache_name: Optional explicit Cache Storage name. Defaults to a
            content-hashed ``hexastack-offline-<digest>`` key.

    Returns:
        The generated Web App Manifest dictionary.

    Raises:
        ImportError: If FastAPI/Starlette response classes are unavailable.

    Notes/Architectural Intent:
        Serves ``sw.js`` with ``Cache-Control: no-cache`` and
        ``Service-Worker-Allowed`` so browsers always validate updates and
        allow scoping from subpaths when needed. When ``offline_path`` is
        configured, only that static fallback page is cached — auth-gated app
        HTML, API responses, WebSockets, and SSE streams remain strictly
        uncached.
    """
    from starlette.responses import HTMLResponse, JSONResponse, Response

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

    if offline_path:
        rendered_offline_html = (
            offline_html
            if offline_html is not None
            else render_offline_fallback_html(
                title=offline_title,
                message=offline_message,
                retry_label=offline_retry_label,
                icon_url=offline_icon_url if offline_icon_url is not None else icon_url,
                theme_color=offline_theme_color or theme_color,
                background_color=offline_background_color or background_color,
                accent_color=offline_accent_color,
                auto_retry_seconds=offline_auto_retry_seconds,
                app_name=short_name or name,
            )
        )
        digest = hashlib.sha256(
            f"{offline_path}:{rendered_offline_html}".encode()
        ).hexdigest()[:12]
        resolved_cache_name = offline_cache_name or f"{_OFFLINE_CACHE_PREFIX}{digest}"
        sw_source = _render_offline_sw_source(
            offline_path=offline_path,
            cache_name=resolved_cache_name,
            gateway_error_fallback=offline_gateway_error_fallback,
        )

        @app.get(offline_path, include_in_schema=False)
        async def _pwa_offline_fallback() -> HTMLResponse:
            return HTMLResponse(
                content=rendered_offline_html,
                headers={"Cache-Control": "no-cache"},
            )

    else:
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
    "render_offline_fallback_html",
    "render_pwa_head_tags",
]
