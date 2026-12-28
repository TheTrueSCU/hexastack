"""Reusable VCR.py / pytest-recording redaction helpers for hermetic HTTP tests.

Notes/Architectural Intent:
    Centralizes secret-scrubbing rules so external HTTP adapter tests (OAuth/OIDC
    JWKS, GitHub Device Flow, GCP APIs, LLM providers, webhooks) never commit
    credentials, bearer tokens, or cookies into recorded YAML cassettes. Pure
    stdlib so importing ``hexastack_core.testing.vcr`` never forces a runtime
    dependency on ``vcrpy`` when the ``testing`` extra is omitted.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from typing import Any

REDACTED_PLACEHOLDER = "<REDACTED>"

DEFAULT_FILTER_HEADERS: tuple[str, ...] = (
    "authorization",
    "cookie",
    "proxy-authorization",
    "set-cookie",
    "x-api-key",
    "x-auth-token",
    "x-github-token",
    "x-goog-api-key",
)

DEFAULT_FILTER_QUERY_PARAMETERS: tuple[str, ...] = (
    "access_token",
    "api_key",
    "client_secret",
    "code",
    "id_token",
    "key",
    "refresh_token",
    "signature",
    "token",
    "x-amz-signature",
)

DEFAULT_FILTER_POST_DATA_PARAMETERS: tuple[str, ...] = (
    "access_token",
    "api_key",
    "client_secret",
    "code",
    "id_token",
    "password",
    "refresh_token",
    "secret",
    "token",
)

DEFAULT_SENSITIVE_JSON_KEYS: frozenset[str] = frozenset(
    {
        "access_token",
        "api_key",
        "client_secret",
        "id_token",
        "password",
        "refresh_token",
        "secret",
        "token",
    }
)


def _redact_json_value(
    value: Any,
    sensitive_keys: frozenset[str],
    placeholder: str,
) -> Any:
    """Recursively replace values for sensitive keys in decoded JSON data."""
    if isinstance(value, dict):
        return {
            key: (
                placeholder
                if str(key).lower() in sensitive_keys
                else _redact_json_value(val, sensitive_keys, placeholder)
            )
            for key, val in value.items()
        }
    if isinstance(value, list):
        return [_redact_json_value(item, sensitive_keys, placeholder) for item in value]
    return value


def scrub_json_body(
    body: bytes | str | None,
    *,
    sensitive_keys: frozenset[str] = DEFAULT_SENSITIVE_JSON_KEYS,
    placeholder: str = REDACTED_PLACEHOLDER,
) -> bytes | str | None:
    """Redact sensitive top-level and nested JSON fields from an HTTP body.

    Args:
        body: Raw request or response body (bytes, str, or None).
        sensitive_keys: Lowercase field names whose values should be replaced.
        placeholder: Replacement string written into redacted fields.

    Returns:
        Body of the same type with sensitive JSON values replaced, or the
        original body unchanged when it is empty or not valid JSON.
    """
    if not body:
        return body

    is_bytes = isinstance(body, bytes)
    text = body.decode("utf-8", errors="ignore") if is_bytes else body
    try:
        parsed = json.loads(text)
    except (json.JSONDecodeError, TypeError, ValueError):
        return body

    if not isinstance(parsed, (dict, list)):
        return body

    redacted = _redact_json_value(parsed, sensitive_keys, placeholder)
    encoded = json.dumps(redacted)
    return encoded.encode("utf-8") if is_bytes else encoded


def scrub_vcr_request(
    request: Any,
    *,
    filter_headers: Iterable[str] = DEFAULT_FILTER_HEADERS,
    sensitive_keys: frozenset[str] = DEFAULT_SENSITIVE_JSON_KEYS,
    placeholder: str = REDACTED_PLACEHOLDER,
) -> Any:
    """Scrub sensitive headers and JSON body fields from a VCR request object.

    Args:
        request: VCR request object passed to ``before_record_request``.
        filter_headers: Header names (case-insensitive) to replace.
        sensitive_keys: Lowercase JSON field names to redact in request body.
        placeholder: Replacement string written into redacted fields.

    Returns:
        The mutated VCR request object safe to persist in a cassette.
    """
    blocked = {name.lower() for name in filter_headers}
    headers = getattr(request, "headers", None)
    if headers is not None:
        for header_name in list(headers.keys()):
            if str(header_name).lower() in blocked:
                headers[header_name] = placeholder

    if hasattr(request, "body"):
        request.body = scrub_json_body(
            request.body,
            sensitive_keys=sensitive_keys,
            placeholder=placeholder,
        )
    return request


def scrub_vcr_response(
    response: dict[str, Any],
    *,
    filter_headers: Iterable[str] = DEFAULT_FILTER_HEADERS,
    sensitive_keys: frozenset[str] = DEFAULT_SENSITIVE_JSON_KEYS,
    placeholder: str = REDACTED_PLACEHOLDER,
) -> dict[str, Any]:
    """Scrub sensitive headers and JSON body fields from a VCR response dict.

    Args:
        response: VCR response mapping passed to ``before_record_response``.
        filter_headers: Header names (case-insensitive) to replace.
        sensitive_keys: Lowercase JSON field names to redact in response body.
        placeholder: Replacement string written into redacted fields.

    Returns:
        The mutated VCR response mapping safe to persist in a cassette.
    """
    blocked = {name.lower() for name in filter_headers}
    headers = response.get("headers")
    if isinstance(headers, dict):
        for header_name in list(headers.keys()):
            if str(header_name).lower() in blocked:
                headers[header_name] = [placeholder]

    body = response.get("body")
    if isinstance(body, dict) and "string" in body:
        body["string"] = scrub_json_body(
            body["string"],
            sensitive_keys=sensitive_keys,
            placeholder=placeholder,
        )
    return response


def build_vcr_config(
    *,
    record_mode: str = "none",
    extra_headers: Sequence[str] = (),
    extra_query_params: Sequence[str] = (),
    extra_post_params: Sequence[str] = (),
) -> dict[str, Any]:
    """Build a hardened ``pytest-recording`` ``vcr_config`` dictionary.

    Args:
        record_mode: Default VCR record mode (defaults to ``"none"`` so PR CI
            is strictly hermetic and fails instead of making live HTTP calls).
        extra_headers: Additional header names to redact.
        extra_query_params: Additional query parameter names to redact.
        extra_post_params: Additional form/POST parameter names to redact.

    Returns:
        Configuration dict ready to return from a ``vcr_config`` pytest fixture.

    Notes/Architectural Intent:
        Defaults to ``record_mode="none"`` so tests replay cassettes offline in
        CI; developers pass ``--record-mode=once`` locally or run the nightly
        live workflow to refresh recordings.
    """
    headers = list(dict.fromkeys([*DEFAULT_FILTER_HEADERS, *extra_headers]))
    query_params = list(
        dict.fromkeys([*DEFAULT_FILTER_QUERY_PARAMETERS, *extra_query_params])
    )
    post_params = list(
        dict.fromkeys([*DEFAULT_FILTER_POST_DATA_PARAMETERS, *extra_post_params])
    )
    return {
        "record_mode": record_mode,
        "filter_headers": [(h, REDACTED_PLACEHOLDER) for h in headers],
        "filter_query_parameters": [(p, REDACTED_PLACEHOLDER) for p in query_params],
        "filter_post_data_parameters": [(p, REDACTED_PLACEHOLDER) for p in post_params],
        "before_record_request": lambda req: scrub_vcr_request(
            req, filter_headers=headers
        ),
        "before_record_response": lambda resp: scrub_vcr_response(
            resp, filter_headers=headers
        ),
        "decode_compressed_response": True,
        "match_on": ["method", "scheme", "host", "port", "path", "query"],
    }


__all__ = [
    "build_vcr_config",
    "DEFAULT_FILTER_HEADERS",
    "DEFAULT_FILTER_POST_DATA_PARAMETERS",
    "DEFAULT_FILTER_QUERY_PARAMETERS",
    "DEFAULT_SENSITIVE_JSON_KEYS",
    "REDACTED_PLACEHOLDER",
    "scrub_json_body",
    "scrub_vcr_request",
    "scrub_vcr_response",
]
