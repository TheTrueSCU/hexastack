"""Atheris coverage-guided and adversarial fuzz harness for CloudEventStruct codecs.

Notes/Architectural Intent:
    Stress tests ``msgspec`` JSON and MessagePack decoders for ``CloudEventStruct``
    and ``CloudEventEnvelope`` conversion against truncated frames, invalid UTF-8,
    deeply nested payloads, and malformed envelope fields to verify clean domain
    or ``msgspec`` error containment without crashes or hangs.
"""

from __future__ import annotations

import contextlib
import json
import random
import sys
import time
from typing import Any

import msgspec
from pydantic import ValidationError

from hexastack_events.domain.serialization import (
    CloudEventStruct,
    MsgspecEnvelopeSerializer,
    decode_cloudevent_bytes,
    decode_cloudevent_msgpack,
    decode_cloudevent_struct_json,
    decode_cloudevent_struct_msgpack,
    encode_cloudevent_struct_json,
    encode_cloudevent_struct_msgpack,
)

try:
    import atheris  # type: ignore[import-not-found]
except ImportError:
    atheris = None  # type: ignore[assignment]

_MAX_PER_CALL_DURATION = 0.25
_MAX_INPUT_BYTES = 16_384
_EXPECTED_DECODE_ERRORS = (
    msgspec.DecodeError,
    msgspec.ValidationError,
    ValidationError,
    RecursionError,
    TypeError,
    ValueError,
)
_JSON_SERIALIZER = MsgspecEnvelopeSerializer(use_msgpack=False)
_MSGPACK_SERIALIZER = MsgspecEnvelopeSerializer(use_msgpack=True)


def fuzz_one_input(data: bytes) -> None:
    """Execute one fuzzed byte buffer against CloudEventStruct JSON/MessagePack decoders.

    Args:
        data: Arbitrary byte sequence from libFuzzer or standalone generator.

    Raises:
        AssertionError: If decoding raises an unexpected exception or round-trip fails.
        TimeoutError: If processing exceeds the per-call latency budget.

    Notes/Architectural Intent:
        Caps input size to avoid OOM from synthetic multi-megabyte inputs while
        still exercising deep nesting, truncated frames, and invalid UTF-8.
    """
    if not data or len(data) > _MAX_INPUT_BYTES:
        return

    t0 = time.perf_counter()

    # 1. Typed CloudEventStruct JSON decoding + envelope conversion + round-trip
    try:
        struct_json = decode_cloudevent_struct_json(data)
    except _EXPECTED_DECODE_ERRORS:
        struct_json = None
    except Exception as exc:
        raise AssertionError(
            f"Unexpected exception in decode_cloudevent_struct_json: {type(exc).__name__}: {exc}"
        ) from exc

    if struct_json is not None:
        reencoded = encode_cloudevent_struct_json(struct_json)
        redecoded = decode_cloudevent_struct_json(reencoded)
        eq_ok = redecoded == struct_json
        assert eq_ok is True
        with contextlib.suppress(ValidationError, ValueError, TypeError):
            envelope = struct_json.to_envelope()
            rebuilt = CloudEventStruct.from_envelope(envelope)
            id_match = rebuilt.id == struct_json.id
            assert id_match is True

    # 2. Typed CloudEventStruct MessagePack decoding + round-trip
    try:
        struct_mp = decode_cloudevent_struct_msgpack(data)
    except _EXPECTED_DECODE_ERRORS:
        struct_mp = None
    except Exception as exc:
        raise AssertionError(
            f"Unexpected exception in decode_cloudevent_struct_msgpack: {type(exc).__name__}: {exc}"
        ) from exc

    if struct_mp is not None:
        reencoded_mp = encode_cloudevent_struct_msgpack(struct_mp)
        redecoded_mp = decode_cloudevent_struct_msgpack(reencoded_mp)
        mp_eq_ok = redecoded_mp == struct_mp
        assert mp_eq_ok is True
        with contextlib.suppress(ValidationError, ValueError, TypeError):
            envelope_mp = struct_mp.to_envelope()
            rebuilt_mp = CloudEventStruct.from_envelope(envelope_mp)
            mp_id_match = rebuilt_mp.id == struct_mp.id
            assert mp_id_match is True

    # 3. Untyped dict decoders and MsgspecEnvelopeSerializer
    for decode_fn in (decode_cloudevent_bytes, decode_cloudevent_msgpack):
        with contextlib.suppress(*_EXPECTED_DECODE_ERRORS):
            decoded = decode_fn(data)
            is_dict = isinstance(decoded, dict)
            assert is_dict is True

    for serializer in (_JSON_SERIALIZER, _MSGPACK_SERIALIZER):
        with contextlib.suppress(*_EXPECTED_DECODE_ERRORS):
            env = serializer.deserialize_envelope(data)
            rewired = serializer.serialize_envelope(env)
            rewired_ok = isinstance(rewired, bytes)
            assert rewired_ok is True

    elapsed = time.perf_counter() - t0
    if elapsed > _MAX_PER_CALL_DURATION:
        raise TimeoutError(
            f"CloudEventStruct decoding took {elapsed:.4f}s (> {_MAX_PER_CALL_DURATION}s)"
        )


def test_fuzz_cloudevent_struct_smoke() -> None:
    """Smoke test CloudEventStruct codec fuzz harness under pytest.

    Returns:
        None.

    Notes/Architectural Intent:
        Executes a small deterministic corpus under pytest so harness regressions
        are caught quickly in PR CI without requiring libFuzzer.
    """
    res = run_standalone(runs=25)
    passed = res["passed"]
    assert passed is True


def run_standalone(runs: int = 100) -> dict[str, Any]:
    """Execute standalone fuzzing loop without requiring native libFuzzer.

    Args:
        runs: Number of synthetic inputs to execute.

    Returns:
        Summary dictionary with run count, pass flag, and elapsed duration.

    Notes/Architectural Intent:
        Exercises valid JSON/MessagePack CloudEvent frames, truncated frames,
        invalid UTF-8, deeply nested dicts, and malformed field types.
    """
    start = time.perf_counter()
    passed = 0
    rng = random.Random(42)  # noqa: S311

    valid_struct = CloudEventStruct(
        id="evt-001",
        source="hexaqueue://controller",
        type="job.submitted",
        time="2026-12-28T00:00:00Z",
        data={"job_id": "j-123", "priority": 1},
    )
    valid_json = encode_cloudevent_struct_json(valid_struct)
    valid_mp = encode_cloudevent_struct_msgpack(valid_struct)

    for i in range(runs):
        choice = i % 6
        if choice == 0:
            payload = valid_json
        elif choice == 1:
            payload = valid_mp
        elif choice == 2:
            # Truncated JSON or MessagePack frame
            base = valid_json if i % 4 == 0 else valid_mp
            cut = rng.randint(1, max(1, len(base) - 1))
            payload = base[:cut]
        elif choice == 3:
            # Deeply nested JSON structure
            depth = rng.randint(5, 40)
            payload = (b'{"a":' * depth) + b"1" + (b"}" * depth)
        elif choice == 4:
            # Malformed envelope field types
            payload = json.dumps(
                {
                    "id": i,
                    "source": None,
                    "type": ["bad"],
                    "time": "not-a-timestamp",
                    "data": "not-a-dict",
                }
            ).encode("utf-8")
        else:
            # Random raw bytes including invalid UTF-8 sequences
            payload = bytes(rng.getrandbits(8) for _ in range(rng.randint(1, 96)))

        fuzz_one_input(payload)
        passed += 1

    duration = time.perf_counter() - start
    return {
        "runs": runs,
        "passed": passed == runs,
        "duration_seconds": duration,
    }


def main() -> None:
    """Entry point for native Atheris or standalone execution.

    Returns:
        None.

    Notes/Architectural Intent:
        Delegates to libFuzzer when Atheris is installed and invoked with corpus
        arguments; otherwise runs the deterministic standalone loop.
    """
    if atheris is not None and len(sys.argv) > 1 and sys.argv[1] != "--standalone":
        atheris.Setup(sys.argv, fuzz_one_input)
        atheris.Fuzz()
    else:
        runs = 1000
        print(f"Running standalone CloudEventStruct fuzzer ({runs} runs)...")  # noqa: T201
        res = run_standalone(runs)
        print(  # noqa: T201
            f"Completed {res['runs']} runs in {res['duration_seconds']:.2f}s (passed: {res['passed']})"
        )


if __name__ == "__main__":
    main()
