"""Unit tests for reusable VCR.py / pytest-recording redaction helpers."""

from __future__ import annotations

import json
from types import SimpleNamespace

from hexastack_core.testing.vcr import (
    REDACTED_PLACEHOLDER,
    build_vcr_config,
    scrub_json_body,
    scrub_vcr_request,
    scrub_vcr_response,
)


def test_scrub_json_body_redacts_nested_tokens_bytes_and_str() -> None:
    payload = {
        "access_token": "gho_secret",
        "nested": [{"refresh_token": "rt_secret", "ok": "value"}],
        "count": 2,
    }
    raw_bytes = json.dumps(payload).encode("utf-8")
    scrubbed_bytes = scrub_json_body(raw_bytes)
    assert isinstance(scrubbed_bytes, bytes)
    decoded = json.loads(scrubbed_bytes.decode("utf-8"))
    assert decoded["access_token"] == REDACTED_PLACEHOLDER
    assert decoded["nested"][0]["refresh_token"] == REDACTED_PLACEHOLDER
    assert decoded["nested"][0]["ok"] == "value"
    assert decoded["count"] == 2

    scrubbed_str = scrub_json_body(json.dumps({"id_token": "jwt_val"}))
    assert isinstance(scrubbed_str, str)
    assert json.loads(scrubbed_str)["id_token"] == REDACTED_PLACEHOLDER


def test_scrub_json_body_passthrough_for_non_json_or_empty() -> None:
    plain = b"not json at all"
    result_plain = scrub_json_body(plain)
    assert result_plain == plain

    result_none = scrub_json_body(None)
    assert result_none is None

    result_scalar = scrub_json_body('"just a string"')
    assert result_scalar == '"just a string"'


def test_scrub_vcr_request_redacts_headers_and_body() -> None:
    req = SimpleNamespace(
        headers={
            "Authorization": "Bearer supersecret",
            "Content-Type": "application/json",
        },
        body=json.dumps(
            {
                "client_secret": "shh",  # pragma: allowlist secret
                "grant_type": "client_credentials",
            }
        ).encode(),
    )
    scrubbed = scrub_vcr_request(req)
    assert scrubbed.headers["Authorization"] == REDACTED_PLACEHOLDER
    assert scrubbed.headers["Content-Type"] == "application/json"
    body = json.loads(scrubbed.body.decode("utf-8"))
    assert body["client_secret"] == REDACTED_PLACEHOLDER
    assert body["grant_type"] == "client_credentials"


def test_scrub_vcr_response_redacts_headers_and_body() -> None:
    resp = {
        "headers": {
            "Set-Cookie": ["session=abc"],
            "Content-Type": ["application/json"],
        },
        "body": {
            "string": json.dumps(
                {"access_token": "tok_123", "token_type": "bearer"}
            ).encode()
        },
    }
    scrubbed = scrub_vcr_response(resp)
    assert scrubbed["headers"]["Set-Cookie"] == [REDACTED_PLACEHOLDER]
    assert scrubbed["headers"]["Content-Type"] == ["application/json"]
    body = json.loads(scrubbed["body"]["string"].decode("utf-8"))
    assert body["access_token"] == REDACTED_PLACEHOLDER
    assert body["token_type"] == "bearer"


def test_build_vcr_config_defaults_to_hermetic_and_includes_extras() -> None:
    config = build_vcr_config(
        extra_headers=("x-custom-secret",),
        extra_query_params=("custom_sig",),
        extra_post_params=("custom_tok",),
    )
    assert config["record_mode"] == "none"
    assert config["decode_compressed_response"] is True
    assert ("x-custom-secret", REDACTED_PLACEHOLDER) in config["filter_headers"]
    assert ("x-goog-api-key", REDACTED_PLACEHOLDER) in config["filter_headers"]
    assert ("custom_sig", REDACTED_PLACEHOLDER) in config["filter_query_parameters"]
    assert ("custom_tok", REDACTED_PLACEHOLDER) in config["filter_post_data_parameters"]
    assert callable(config["before_record_request"])
    assert callable(config["before_record_response"])
