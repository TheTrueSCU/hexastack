"""Nightly live Gemini integration test (skipped when GEMINI_API_KEY is unset)."""

from __future__ import annotations

import os

import httpx
import pytest

_GEMINI_MODEL = os.environ.get("HEXASTACK_LIVE_GEMINI_MODEL", "gemini-3.8-flash")


@pytest.mark.live_ai
def test_gemini_live_generate_content_smoke() -> None:
    """Verify live Gemini REST connectivity using the nightly API key secret."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        pytest.skip("GEMINI_API_KEY is not set; skipping live AI smoke test.")

    response = httpx.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{_GEMINI_MODEL}:generateContent",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        json={
            "contents": [{"parts": [{"text": "Reply with exactly: PONG"}]}],
            "generationConfig": {"temperature": 0.0, "maxOutputTokens": 256},
        },
        timeout=30.0,
    )
    assert response.status_code == 200
    payload = response.json()
    text = payload["candidates"][0]["content"]["parts"][0]["text"]
    assert "PONG" in text.upper()
