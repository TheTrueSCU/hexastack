"""High-performance serialization and deserialization engine using msgspec.

Notes/Architectural Intent:
    Provides ultra-low-latency JSON and MessagePack encoders/decoders for CloudEvents
    and Outbox payloads with schema-cached encoders and zero-copy byte buffer handling.
"""

from __future__ import annotations

from functools import singledispatch

import msgspec
from pydantic import BaseModel

from hexastack_events.domain.models import CloudEventEnvelope

__all__ = [
    "CloudEventStruct",
    "decode_cloudevent_bytes",
    "decode_cloudevent_msgpack",
    "decode_cloudevent_struct_json",
    "decode_cloudevent_struct_msgpack",
    "encode_cloudevent_bytes",
    "encode_cloudevent_msgpack",
    "encode_cloudevent_struct_json",
    "encode_cloudevent_struct_msgpack",
    "format_event_payload",
    "MsgspecEnvelopeSerializer",
]


class CloudEventStruct(msgspec.Struct, frozen=True):
    """Typed CloudEvents 1.0 envelope for zero-copy msgspec JSON/MessagePack decoding.

    Notes/Architectural Intent:
        Provides strict schema-validated decoding at high-throughput service
        boundaries (such as Hexaqueue control-plane and executor event streams)
        without incurring Pydantic model validation overhead per envelope.
    """

    id: str
    source: str
    type: str
    time: str
    data: dict[str, object]
    specversion: str = "1.0"
    datacontenttype: str = "application/json"
    correlationid: str | None = None
    tenantid: str | None = None

    def to_envelope(self) -> CloudEventEnvelope:
        """Convert this struct to a Pydantic ``CloudEventEnvelope`` model."""
        return CloudEventEnvelope(
            specversion=self.specversion,
            id=self.id,
            source=self.source,
            type=self.type,
            time=self.time,
            datacontenttype=self.datacontenttype,
            correlationid=self.correlationid,
            tenantid=self.tenantid,
            data=self.data,
        )

    @classmethod
    def from_envelope(cls, envelope: CloudEventEnvelope) -> CloudEventStruct:
        """Construct a ``CloudEventStruct`` from a ``CloudEventEnvelope``."""
        return cls(
            specversion=envelope.specversion,
            id=envelope.id,
            source=envelope.source,
            type=envelope.type,
            time=envelope.time,
            datacontenttype=envelope.datacontenttype,
            correlationid=envelope.correlationid,
            tenantid=envelope.tenantid,
            data=envelope.data,
        )


_JSON_ENCODER = msgspec.json.Encoder()
_MSGPACK_ENCODER = msgspec.msgpack.Encoder()

_CLOUDEVENT_JSON_DECODER = msgspec.json.Decoder(type=dict[str, object])
_CLOUDEVENT_MSGPACK_DECODER = msgspec.msgpack.Decoder(type=dict[str, object])
_CLOUDEVENT_STRUCT_JSON_DECODER = msgspec.json.Decoder(type=CloudEventStruct)
_CLOUDEVENT_STRUCT_MSGPACK_DECODER = msgspec.msgpack.Decoder(type=CloudEventStruct)


def encode_cloudevent_struct_json(event: CloudEventStruct) -> bytes:
    """Encode a typed ``CloudEventStruct`` to UTF-8 JSON bytes.

    Args:
        event: Typed CloudEventStruct instance.

    Returns:
        UTF-8 JSON wire bytes.
    """
    return _JSON_ENCODER.encode(event)


def decode_cloudevent_struct_json(data: bytes | bytearray) -> CloudEventStruct:
    """Decode UTF-8 JSON bytes into a schema-validated ``CloudEventStruct``.

    Args:
        data: Raw UTF-8 JSON byte buffer.

    Returns:
        Validated ``CloudEventStruct`` instance.

    Raises:
        msgspec.DecodeError: If input is malformed JSON.
        msgspec.ValidationError: If required CloudEvent fields are missing or mistyped.
    """
    return _CLOUDEVENT_STRUCT_JSON_DECODER.decode(data)


def encode_cloudevent_struct_msgpack(event: CloudEventStruct) -> bytes:
    """Encode a typed ``CloudEventStruct`` to binary MessagePack bytes.

    Args:
        event: Typed CloudEventStruct instance.

    Returns:
        Binary MessagePack wire bytes.
    """
    return _MSGPACK_ENCODER.encode(event)


def decode_cloudevent_struct_msgpack(data: bytes | bytearray) -> CloudEventStruct:
    """Decode binary MessagePack bytes into a schema-validated ``CloudEventStruct``.

    Args:
        data: Raw MessagePack byte buffer.

    Returns:
        Validated ``CloudEventStruct`` instance.

    Raises:
        msgspec.DecodeError: If input is malformed MessagePack.
        msgspec.ValidationError: If required CloudEvent fields are missing or mistyped.
    """
    return _CLOUDEVENT_STRUCT_MSGPACK_DECODER.decode(data)


@singledispatch
def format_event_payload(event: object) -> dict[str, object]:
    """Standardize domain events, models, or envelopes into a normalized dictionary payload.

    Args:
        event: Event instance, dictionary, or data model to format.

    Returns:
        Standardized dictionary payload ready for wire encoding.

    Raises:
        TypeError: If the object type has no registered single-dispatch adapter.

    Notes/Architectural Intent:
        Employs functools.singledispatch to allow domain packages and third-party modules
        to register specialized event serializers without monkey-patching or subclassing.
    """
    raise TypeError(
        f"Unsupported event payload type for serialization: {type(event).__name__}"
    )


@format_event_payload.register(dict)
def _format_dict(event: dict[str, object]) -> dict[str, object]:
    return event


@format_event_payload.register(BaseModel)
def _format_basemodel(event: BaseModel) -> dict[str, object]:
    return event.model_dump()


def encode_cloudevent_bytes(envelope: object) -> bytes:
    """Encode a CloudEvent envelope or domain event to optimized UTF-8 JSON bytes using msgspec.

    Args:
        envelope: CloudEventEnvelope instance, domain event, or raw dictionary.

    Returns:
        UTF-8 encoded JSON bytes.

    Raises:
        msgspec.EncodeError: If payload contains non-serializable objects.
    """
    payload = format_event_payload(envelope)
    return _JSON_ENCODER.encode(payload)


def decode_cloudevent_bytes(data: bytes | bytearray) -> dict[str, object]:
    """Decode UTF-8 JSON bytes into a CloudEvent dictionary using msgspec.

    Args:
        data: UTF-8 encoded JSON bytes buffer.

    Returns:
        Dictionary representation of CloudEvent.

    Raises:
        msgspec.DecodeError: If byte stream is not valid JSON.
    """
    return _CLOUDEVENT_JSON_DECODER.decode(data)


def encode_cloudevent_msgpack(envelope: object) -> bytes:
    """Encode a CloudEvent envelope or domain event to binary MessagePack format using msgspec.

    Args:
        envelope: CloudEventEnvelope instance, domain event, or raw dictionary.

    Returns:
        Binary MessagePack bytes.

    Raises:
        msgspec.EncodeError: If payload cannot be encoded to MessagePack.
    """
    payload = format_event_payload(envelope)
    return _MSGPACK_ENCODER.encode(payload)


def decode_cloudevent_msgpack(data: bytes | bytearray) -> dict[str, object]:
    """Decode MessagePack binary payload into a CloudEvent dictionary using msgspec.

    Args:
        data: Raw MessagePack byte buffer.

    Returns:
        Dictionary representation of CloudEvent.

    Raises:
        msgspec.DecodeError: If byte stream is not valid MessagePack.
    """
    return _CLOUDEVENT_MSGPACK_DECODER.decode(data)


class MsgspecEnvelopeSerializer:
    """Fast serialization and envelope bundling adapter powered by msgspec.

    Notes/Architectural Intent:
        Wraps OutboxRecord payloads and CloudEvent envelopes into standardized,
        high-throughput byte buffers supporting both JSON and MessagePack formats.
    """

    def __init__(self, use_msgpack: bool = False) -> None:
        """Initialize serializer with chosen wire format.

        Args:
            use_msgpack: If True, uses MessagePack binary serialization; otherwise UTF-8 JSON.
        """
        self._use_msgpack = use_msgpack

    def serialize_envelope(self, envelope: CloudEventEnvelope) -> bytes:
        """Serialize CloudEvent envelope into wire format bytes.

        Args:
            envelope: CloudEventEnvelope domain instance.

        Returns:
            Encoded bytes.
        """
        if self._use_msgpack:
            return encode_cloudevent_msgpack(envelope)
        return encode_cloudevent_bytes(envelope)

    def deserialize_envelope(self, data: bytes) -> CloudEventEnvelope:
        """Deserialize wire format bytes back into CloudEventEnvelope domain instance.

        Args:
            data: Raw wire format byte buffer.

        Returns:
            Instantiated CloudEventEnvelope.
        """
        if self._use_msgpack:
            raw_dict = decode_cloudevent_msgpack(data)
        else:
            raw_dict = decode_cloudevent_bytes(data)
        return CloudEventEnvelope.model_validate(raw_dict)
