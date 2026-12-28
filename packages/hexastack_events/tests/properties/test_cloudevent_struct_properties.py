"""Hypothesis property tests for CloudEventStruct msgspec JSON/MessagePack codecs.

Notes/Architectural Intent:
    Verifies round-trip fidelity and malformed-input error containment for the
    zero-copy ``CloudEventStruct`` wire decoders added in ``hexastack-events``.
"""

from __future__ import annotations

import msgspec
from hypothesis import given, settings
from hypothesis import strategies as st

from hexastack_events.domain.serialization import (
    CloudEventStruct,
    decode_cloudevent_struct_json,
    decode_cloudevent_struct_msgpack,
    encode_cloudevent_struct_json,
    encode_cloudevent_struct_msgpack,
)

_NON_EMPTY_TEXT = st.text(min_size=1, max_size=64)
_OPTIONAL_TEXT = st.none() | st.text(max_size=64)
_JSON_SCALARS = (
    st.none()
    | st.booleans()
    | st.integers(min_value=-(2**53), max_value=2**53)
    | st.text(max_size=64)
)
_EVENT_DATA = st.dictionaries(
    keys=st.text(min_size=1, max_size=24),
    values=_JSON_SCALARS,
    max_size=8,
)
_CLOUDEVENT_STRUCTS = st.builds(
    CloudEventStruct,
    id=_NON_EMPTY_TEXT,
    source=_NON_EMPTY_TEXT,
    type=_NON_EMPTY_TEXT,
    time=st.just("2026-12-28T00:00:00Z"),
    data=_EVENT_DATA,
    specversion=st.just("1.0"),
    datacontenttype=st.just("application/json"),
    correlationid=_OPTIONAL_TEXT,
    tenantid=_OPTIONAL_TEXT,
)


@given(event=_CLOUDEVENT_STRUCTS)
@settings(max_examples=75, deadline=None)
def test_cloudevent_struct_json_roundtrip(event: CloudEventStruct) -> None:
    """Verify JSON encode/decode preserves every field of CloudEventStruct.

    Args:
        event: Generated ``CloudEventStruct`` instance.

    Returns:
        None.

    Notes/Architectural Intent:
        Guarantees lossless wire round-trips at control-plane JSON boundaries.
    """
    raw = encode_cloudevent_struct_json(event)
    decoded = decode_cloudevent_struct_json(raw)
    matches = decoded == event
    assert matches is True


@given(event=_CLOUDEVENT_STRUCTS)
@settings(max_examples=75, deadline=None)
def test_cloudevent_struct_msgpack_roundtrip(event: CloudEventStruct) -> None:
    """Verify MessagePack encode/decode preserves every field of CloudEventStruct.

    Args:
        event: Generated ``CloudEventStruct`` instance.

    Returns:
        None.

    Notes/Architectural Intent:
        Guarantees lossless binary wire round-trips for high-throughput event streams.
    """
    raw = encode_cloudevent_struct_msgpack(event)
    decoded = decode_cloudevent_struct_msgpack(raw)
    matches = decoded == event
    assert matches is True


@given(event=_CLOUDEVENT_STRUCTS)
@settings(max_examples=50, deadline=None)
def test_cloudevent_struct_envelope_roundtrip(event: CloudEventStruct) -> None:
    """Verify bidirectional conversion between CloudEventStruct and CloudEventEnvelope.

    Args:
        event: Generated ``CloudEventStruct`` instance.

    Returns:
        None.

    Notes/Architectural Intent:
        Ensures the fast msgspec boundary stays schema-compatible with the
        Pydantic ``CloudEventEnvelope`` domain model.
    """
    envelope = event.to_envelope()
    rebuilt = CloudEventStruct.from_envelope(envelope)
    same_id = rebuilt.id == event.id
    same_source = rebuilt.source == event.source
    same_type = rebuilt.type == event.type
    same_data = rebuilt.data == event.data
    assert same_id is True
    assert same_source is True
    assert same_type is True
    assert same_data is True


@given(payload=st.binary(min_size=0, max_size=256))
@settings(max_examples=100, deadline=None)
def test_cloudevent_struct_malformed_bytes_contained(payload: bytes) -> None:
    """Verify arbitrary binary inputs only yield msgspec decode/validation errors.

    Args:
        payload: Arbitrary binary buffer.

    Returns:
        None.

    Notes/Architectural Intent:
        Confirms untrusted wire frames cannot trigger unexpected runtime exceptions
        in either JSON or MessagePack strict struct decoders.
    """
    for decoder in (decode_cloudevent_struct_json, decode_cloudevent_struct_msgpack):
        try:
            decoded = decoder(payload)
        except (msgspec.DecodeError, msgspec.ValidationError):
            continue
        is_struct = isinstance(decoded, CloudEventStruct)
        assert is_struct is True
