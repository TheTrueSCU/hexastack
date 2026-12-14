"""Unit tests for opt-in PWA helpers in `pwa.py`."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hexastack_ui.adapters.nicegui import pwa as pwa_mod


def test_build_web_manifest_defaults_and_icon_url() -> None:
    """Verify build_web_manifest constructs W3C manifest fields and expands icon_url."""
    manifest = pwa_mod.build_web_manifest(
        name="Hexaqueue Console",
        short_name="Hexaqueue",
        start_url="/dashboard/ui",
        scope="/dashboard/",
        description="Distributed job queue UI",
        icon_url="/static/logo.png",
    )

    assert manifest["name"] == "Hexaqueue Console"
    assert manifest["short_name"] == "Hexaqueue"
    assert manifest["start_url"] == "/dashboard/ui"
    assert manifest["scope"] == "/dashboard/"
    assert manifest["display"] == "standalone"
    assert manifest["description"] == "Distributed job queue UI"
    assert len(manifest["icons"]) == 2
    assert manifest["icons"][0]["sizes"] == "192x192"
    assert manifest["icons"][1]["sizes"] == "512x512"


def test_mount_pwa_assets_serves_manifest_and_passthrough_sw() -> None:
    """Verify mount_pwa_assets registers manifest.webmanifest and sw.js routes."""
    app = FastAPI()
    manifest = pwa_mod.mount_pwa_assets(
        app,
        name="Test App",
        scope="/app/",
        start_url="/app/ui",
        icon_url="/app/icon.png",
    )
    assert manifest["name"] == "Test App"

    client = TestClient(app)
    manifest_res = client.get("/manifest.webmanifest")
    assert manifest_res.status_code == 200
    assert manifest_res.headers["content-type"].startswith("application/manifest+json")
    assert manifest_res.json()["short_name"] == "Test App"

    sw_res = client.get("/sw.js")
    assert sw_res.status_code == 200
    assert "javascript" in sw_res.headers["content-type"]
    assert sw_res.headers["service-worker-allowed"] == "/app/"
    assert sw_res.headers["cache-control"] == "no-cache"
    assert "/_nicegui_ws" in sw_res.text


def test_render_pwa_head_tags_escapes_and_registers_sw(monkeypatch: Any) -> None:
    """Verify render_pwa_head_tags emits escaped tags and SW registration script."""
    head_calls: list[tuple[str, bool]] = []

    def _add_head_html(content: str, *, shared: bool = False) -> None:
        head_calls.append((content, shared))

    monkeypatch.setattr(pwa_mod, "ui", SimpleNamespace(add_head_html=_add_head_html))

    pwa_mod.render_pwa_head_tags(
        manifest_path="/app/manifest.webmanifest",
        sw_path="/app/sw.js",
        scope="/app/",
        theme_color="#112233",
        apple_touch_icon="/app/apple.png",
        apple_mobile_web_app_title='My "App"',
        shared=True,
    )

    assert len(head_calls) == 1
    rendered, is_shared = head_calls[0]
    assert is_shared is True
    assert '<link rel="manifest" href="/app/manifest.webmanifest">' in rendered
    assert '<meta name="theme-color" content="#112233">' in rendered
    assert '<meta name="apple-mobile-web-app-capable" content="yes">' in rendered
    assert '<link rel="apple-touch-icon" href="/app/apple.png">' in rendered
    assert 'content="My &quot;App&quot;"' in rendered
    assert "navigator.serviceWorker.register" in rendered
    assert '"/app/sw.js"' in rendered


def test_load_sw_source_falls_back_when_static_dir_missing(monkeypatch: Any) -> None:
    """Verify _load_sw_source falls back to embedded script if static dir is None."""
    monkeypatch.setattr(pwa_mod, "resolve_static_dir", lambda: None)
    source = pwa_mod._load_sw_source()
    assert "skipWaiting" in source
    assert "fetch(event.request)" in source


def test_mount_pwa_assets_with_offline_fallback_and_gateway_statuses() -> None:
    """Verify opt-in offline_path mounts fallback HTML and renders sw_offline.js."""
    app = FastAPI()
    pwa_mod.mount_pwa_assets(
        app,
        name="Hexaqueue Console",
        short_name="Hexaqueue",
        scope="/dashboard/",
        start_url="/dashboard/ui",
        icon_url="/dashboard/static/logo.png",
        offline_path="/dashboard/offline.html",
        offline_title="Dashboard unreachable",
        offline_message="Check <Tailscale> & retry.",
        offline_retry_label="Retry now",
        offline_auto_retry_seconds=20,
    )

    client = TestClient(app)
    offline_res = client.get("/dashboard/offline.html")
    assert offline_res.status_code == 200
    assert offline_res.headers["content-type"].startswith("text/html")
    assert offline_res.headers["cache-control"] == "no-cache"
    html_body = offline_res.text
    assert '<html lang="en">' in html_body
    assert "Hexaqueue — Dashboard unreachable" in html_body
    assert "Check &lt;Tailscale&gt; &amp; retry." in html_body
    assert 'data-interval-ms="20000"' in html_body
    assert 'role="status" aria-live="polite"' in html_body
    assert 'id="retry-btn"' in html_body
    assert "checkReachability" in html_body

    sw_res = client.get("/sw.js")
    assert sw_res.status_code == 200
    sw_text = sw_res.text
    assert 'const OFFLINE_URL = "/dashboard/offline.html";' in sw_text
    assert "hexastack-offline-" in sw_text
    assert "new Set([502, 503, 504])" in sw_text
    assert 'event.request.mode !== "navigate"' in sw_text
    assert "/_nicegui_ws" in sw_text
    assert "/events" in sw_text
    assert "/health" in sw_text


def test_mount_pwa_assets_offline_custom_html_and_no_gateway_fallback() -> None:
    """Verify offline_html override and offline_gateway_error_fallback=False."""
    app = FastAPI()
    custom_html = "<!DOCTYPE html><html><body><h1>Custom Offline</h1></body></html>"
    pwa_mod.mount_pwa_assets(
        app,
        name="Custom App",
        offline_path="/offline.html",
        offline_html=custom_html,
        offline_gateway_error_fallback=False,
        offline_cache_name="custom-offline-v1",
    )

    client = TestClient(app)
    offline_res = client.get("/offline.html")
    assert offline_res.status_code == 200
    assert offline_res.text == custom_html

    sw_res = client.get("/sw.js")
    assert sw_res.status_code == 200
    assert 'const CACHE_NAME = "custom-offline-v1";' in sw_res.text
    assert "new Set([])" in sw_res.text


def test_render_offline_fallback_html_disables_auto_retry_and_missing_static(
    monkeypatch: Any,
) -> None:
    """Verify disabling auto-retry and fallback when static dir is unavailable."""
    html_no_poll = pwa_mod.render_offline_fallback_html(auto_retry_seconds=None)
    assert 'data-interval-ms="0"' in html_no_poll
    assert "Automatic check every" not in html_no_poll

    monkeypatch.setattr(pwa_mod, "resolve_static_dir", lambda: None)
    assert pwa_mod._load_static_text("offline_fallback.js") == ""
    fallback_sw = pwa_mod._render_offline_sw_source(
        offline_path="/offline.html",
        cache_name="test-cache",
        gateway_error_fallback=True,
    )
    assert "skipWaiting" in fallback_sw
    assert "fetch(event.request)" in fallback_sw
