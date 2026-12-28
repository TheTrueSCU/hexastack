"""Hermetic VCR.py cassette replay tests for Gemini HTTP integration."""

from __future__ import annotations

import httpx
import pytest


@pytest.mark.vcr
def test_gemini_generate_content_replays_redacted_cassette() -> None:
    """Replay a redacted Gemini generateContent cassette strictly offline."""
    response = httpx.post(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": "dummy-local-test-key",
        },
        json={
            "contents": [{"parts": [{"text": "Reply with exactly: PONG"}]}],
            "generationConfig": {"temperature": 0.0, "maxOutputTokens": 64},
        },
        timeout=10.0,
    )
    assert response.status_code == 200
    payload = response.json()
    text = payload["candidates"][0]["content"]["parts"][0]["text"]
    assert text == "PONG"
