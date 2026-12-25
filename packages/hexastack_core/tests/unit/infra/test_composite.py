"""Unit and Hypothesis property tests for hexastack_core.infra.composite."""

from __future__ import annotations

import abc
from collections.abc import Sequence
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from hexastack_core.exceptions import HexastackError
from hexastack_core.infra.composite import (
    CompositeAdapter,
    CompositeConfigurationError,
    ExecutionMode,
    all_true,
    any_true,
    compose_adapters,
    concat_lists,
    consolidate,
    first_non_none,
    get_consolidator,
    get_consolidators,
    is_single_adapter_only,
    last_result,
    merge_dicts,
    register_consolidator,
    single_adapter_only,
)


class _DummyPort:
    def check(self, value: str) -> bool:
        return False

    def lookup(self, key: str) -> str | None:
        return None

    def collect(self, key: str) -> list[str]:
        return []

    def meta(self) -> dict[str, int]:
        return {}

    async def async_notify(self, msg: str) -> str:
        return msg


class _DummyAdapter(_DummyPort):
    label: str

    def __init__(
        self,
        label: str,
        *,
        check_result: bool = True,
        lookup_result: str | None = None,
        collect_result: list[str] | None = None,
        meta_result: dict[str, int] | None = None,
        fail: bool = False,
        log: list[str] | None = None,
    ) -> None:
        self.label = label
        self._check_result = check_result
        self._lookup_result = lookup_result
        self._collect_result = collect_result or []
        self._meta_result = meta_result or {}
        self._fail = fail
        self._log = log

    def check(self, value: str) -> bool:
        if self._log is not None:
            self._log.append(f"check:{self.label}:{value}")
        if self._fail:
            raise RuntimeError(f"boom:{self.label}")
        return self._check_result

    def lookup(self, key: str) -> str | None:
        if self._log is not None:
            self._log.append(f"lookup:{self.label}:{key}")
        return self._lookup_result

    def collect(self, key: str) -> list[str]:
        _ = key
        return list(self._collect_result)

    def meta(self) -> dict[str, int]:
        return dict(self._meta_result)

    async def async_notify(self, msg: str) -> str:
        if self._log is not None:
            self._log.append(f"async:{self.label}:{msg}")
        if self._fail:
            raise RuntimeError(f"async-boom:{self.label}")
        return f"{self.label}:{msg}"


def test_builtin_consolidators() -> None:
    """Verify all built-in consolidator helpers produce deterministic outputs."""
    assert first_non_none([None, "a", "b"]) == "a"
    assert first_non_none([None, None]) is None
    assert last_result([]) is None
    assert last_result(["a", "b"]) == "b"
    assert all_true([True, 1, "x"]) is True
    assert all_true([True, False]) is False
    assert any_true([False, 0, "x"]) is True
    assert any_true([False, 0]) is False
    assert merge_dicts([{"a": 1}, None, {"a": 2, "b": 3}]) == {"a": 2, "b": 3}
    assert concat_lists([["a"], None, ["b", "c"]]) == ["a", "b", "c"]


def test_composite_requires_non_empty_adapters() -> None:
    """Verify empty adapter list raises ValueError."""
    with pytest.raises(ValueError, match="at least one adapter"):
        CompositeAdapter([])


def test_composite_flattens_and_preserves_order() -> None:
    """Verify nested CompositeAdapter instances flatten in registration order."""

    class _LookupPort(_DummyPort):
        @consolidate(first_non_none)
        def lookup(self, key: str) -> str | None:
            return None

    call_log: list[str] = []
    a = _DummyAdapter("a", lookup_result=None, log=call_log)
    b = _DummyAdapter("b", lookup_result="from-b", log=call_log)
    c = _DummyAdapter("c", lookup_result="from-c", log=call_log)

    inner = CompositeAdapter([a, b], port=_LookupPort)
    outer = CompositeAdapter([inner, c], port=_LookupPort)

    assert outer.adapters == (a, b, c)
    result = outer.lookup("k")
    assert result == "from-b"
    assert call_log == ["lookup:a:k", "lookup:b:k", "lookup:c:k"]


def test_composite_port_consolidators_and_decorators() -> None:
    """Verify @consolidate, register_consolidator, get_consolidator, and @single_adapter_only."""

    class _LocalPort(_DummyPort):
        pass

    @single_adapter_only
    class _SingletonPort:
        pass

    assert is_single_adapter_only(_LocalPort) is False
    assert is_single_adapter_only(_SingletonPort) is True
    assert get_consolidators(None) == {}
    assert get_consolidator(None, "check") is None
    assert get_consolidator(_LocalPort, "nonexistent") is None

    def _custom_check(results: Sequence[Any]) -> bool:
        return all_true(results)

    register_consolidator(_LocalPort, "check", _custom_check)
    assert get_consolidator(_LocalPort, "check") is _custom_check
    consolidators = get_consolidators(_LocalPort)
    assert "check" in consolidators

    a = _DummyAdapter("a", check_result=True)
    b = _DummyAdapter("b", check_result=False)
    proxy = compose_adapters([a, b], port=_LocalPort)
    assert proxy.check("v") is False
    raw_proxy: Any = proxy
    assert raw_proxy.label == "a"


def test_consolidate_method_decorator_and_inheritance() -> None:
    """Verify @consolidate attaches directly to port methods and inherits via MRO."""

    class _BasePort(abc.ABC):
        @abc.abstractmethod
        @consolidate(all_true)
        def check(self, value: str) -> bool:
            """Check value."""

        @consolidate(merge_dicts)
        @abc.abstractmethod
        def meta(self) -> dict[str, int]:
            """Return metadata."""

    class _EmptyChild(_BasePort):
        pass

    assert get_consolidator(_BasePort, "check") is all_true
    assert get_consolidator(_BasePort, "meta") is merge_dicts
    assert get_consolidator(_EmptyChild, "check") is all_true
    assert get_consolidator(_EmptyChild, "meta") is merge_dicts
    assert get_consolidators(_BasePort) == {"check": all_true, "meta": merge_dicts}

    a = _DummyAdapter("a", check_result=True, meta_result={"x": 1})
    b = _DummyAdapter("b", check_result=False, meta_result={"y": 2})
    proxy = CompositeAdapter([a, b], port=_BasePort)
    assert proxy.check("v") is False
    assert proxy.meta() == {"x": 1, "y": 2}


def test_single_adapter_only_rejects_consolidators() -> None:
    """Verify @single_adapter_only and register_consolidator reject contradictions."""
    with pytest.raises(
        CompositeConfigurationError, match="single_adapter_only.*check"
    ) as exc:

        @single_adapter_only
        class _InvalidPort:
            @consolidate(all_true)
            def check(self) -> bool:
                return True

    assert isinstance(exc.value, TypeError)
    assert isinstance(exc.value, HexastackError)

    class _BaseWithConsolidator:
        @consolidate(merge_dicts)
        def meta(self) -> dict[str, int]:
            return {}

    with pytest.raises(CompositeConfigurationError, match="single_adapter_only.*meta"):

        @single_adapter_only
        class _InvalidChild(_BaseWithConsolidator):
            pass

    @single_adapter_only
    class _CleanSingleton:
        def check(self) -> bool:
            return True

    with pytest.raises(CompositeConfigurationError, match="single_adapter_only.*check"):
        register_consolidator(_CleanSingleton, "check", all_true)


def test_composite_dunder_attribute_raises() -> None:
    """Verify dunder attribute access raises AttributeError instead of dispatching."""
    proxy = CompositeAdapter([_DummyAdapter("a")])
    with pytest.raises(AttributeError):
        _ = proxy.__missing_dunder__


def test_composite_sync_error_handling() -> None:
    """Verify port-declared fail_fast=True propagates and fail_fast=False collects."""

    class _FastPort:
        @consolidate(all_true, fail_fast=True)
        def check(self, value: str) -> bool:
            return False

    class _ResilientPort:
        @consolidate(all_true, fail_fast=False)
        def check(self, value: str) -> bool:
            return False

    bad = _DummyAdapter("bad", fail=True)
    good = _DummyAdapter("good", check_result=True)

    fast = CompositeAdapter([bad, good], port=_FastPort)
    with pytest.raises(RuntimeError, match="boom:bad"):
        fast.check("x")

    resilient = CompositeAdapter([bad, good], port=_ResilientPort)
    assert resilient.check("x") is True

    all_bad = CompositeAdapter(
        [bad, _DummyAdapter("bad2", fail=True)], port=_ResilientPort
    )
    with pytest.raises(ExceptionGroup, match="All adapters failed"):
        all_bad.check("x")


async def test_composite_async_dispatch_and_errors() -> None:
    """Verify async method fan-out, ordering, and error handling."""

    class _FastAsyncPort:
        @consolidate(lambda rs: list(rs), fail_fast=True)
        async def async_notify(self, msg: str) -> str:
            return msg

    class _ResilientAsyncPort:
        @consolidate(last_result, fail_fast=False)
        async def async_notify(self, msg: str) -> str:
            return msg

    call_log: list[str] = []
    a = _DummyAdapter("a", log=call_log)
    b = _DummyAdapter("b", log=call_log)
    proxy = CompositeAdapter([a, b], port=_FastAsyncPort)
    result = await proxy.async_notify("hi")
    assert result == ["a:hi", "b:hi"]
    assert call_log == ["async:a:hi", "async:b:hi"]

    bad = _DummyAdapter("bad", fail=True)
    fast = CompositeAdapter([bad, b], port=_FastAsyncPort)
    with pytest.raises(RuntimeError, match="async-boom:bad"):
        await fast.async_notify("hi")

    resilient = CompositeAdapter([bad, b], port=_ResilientAsyncPort)
    assert await resilient.async_notify("hi") == "b:hi"

    all_bad = CompositeAdapter(
        [bad, _DummyAdapter("bad2", fail=True)],
        port=_ResilientAsyncPort,
    )
    with pytest.raises(ExceptionGroup, match="All adapters failed"):
        await all_bad.async_notify("hi")


@given(labels=st.lists(st.text(min_size=1, max_size=5), min_size=1, max_size=8))
def test_property_flattening_and_ordering_invariant(labels: list[str]) -> None:
    """Property: left-folding CompositeAdapter always flattens and preserves order."""
    adapters = [_DummyAdapter(label) for label in labels]
    acc = CompositeAdapter([adapters[0]])
    for adapter in adapters[1:]:
        acc = CompositeAdapter([acc, adapter])

    assert [a.label for a in acc.adapters] == labels
    assert not any(isinstance(a, CompositeAdapter) for a in acc.adapters)


def test_composite_sync_short_circuit_stops_on_first_hit() -> None:
    """Verify SHORT_CIRCUIT stops calling later adapters after first non-None hit."""

    class _StorageLikePort:
        @consolidate(first_non_none, execution=ExecutionMode.SHORT_CIRCUIT)
        def lookup(self, key: str) -> str | None:
            return None

    call_log: list[str] = []
    local = _DummyAdapter("local", lookup_result=None, log=call_log)
    regional = _DummyAdapter("regional", lookup_result="found", log=call_log)
    archive = _DummyAdapter("archive", lookup_result="old", log=call_log)

    proxy = CompositeAdapter([local, regional, archive], port=_StorageLikePort)
    assert proxy.lookup("obj-1") == "found"
    assert call_log == ["lookup:local:obj-1", "lookup:regional:obj-1"]


async def test_composite_async_short_circuit_stops_on_first_hit() -> None:
    """Verify async SHORT_CIRCUIT stops after matching custom stop_when."""

    class _AsyncLookupPort:
        @consolidate(
            first_non_none,
            execution=ExecutionMode.SHORT_CIRCUIT,
            stop_when=lambda v: str(v).endswith(":hi"),
        )
        async def async_notify(self, msg: str) -> str:
            return msg

    call_log: list[str] = []
    first = _DummyAdapter("first", log=call_log)
    second = _DummyAdapter("second", log=call_log)

    proxy = CompositeAdapter([first, second], port=_AsyncLookupPort)
    result = await proxy.async_notify("hi")
    assert result == "first:hi"
    assert call_log == ["async:first:hi"]


def test_composite_sync_parallel_preserves_order_and_errors() -> None:
    """Verify sync PARALLEL executes adapters and preserves registration order."""

    class _ParallelFastPort:
        @consolidate(
            lambda rs: list(rs), execution=ExecutionMode.PARALLEL, fail_fast=True
        )
        def check(self, value: str) -> bool:
            return False

    class _ParallelResilientPort:
        @consolidate(all_true, execution=ExecutionMode.PARALLEL, fail_fast=False)
        def check(self, value: str) -> bool:
            return False

    a = _DummyAdapter("a", check_result=True)
    b = _DummyAdapter("b", check_result=False)
    proxy = CompositeAdapter([a, b], port=_ParallelFastPort)
    assert proxy.check("x") == [True, False]

    bad = _DummyAdapter("bad", fail=True)
    resilient = CompositeAdapter([bad, a], port=_ParallelResilientPort)
    assert resilient.check("x") is True

    fast = CompositeAdapter([bad, a], port=_ParallelFastPort)
    with pytest.raises(RuntimeError, match="boom:bad"):
        fast.check("x")


async def test_composite_async_parallel_preserves_order_and_errors() -> None:
    """Verify async PARALLEL gathers concurrently in registration order."""

    class _ParallelFastAsyncPort:
        @consolidate(
            lambda rs: list(rs), execution=ExecutionMode.PARALLEL, fail_fast=True
        )
        async def async_notify(self, msg: str) -> str:
            return msg

    class _ParallelResilientAsyncPort:
        @consolidate(last_result, execution=ExecutionMode.PARALLEL, fail_fast=False)
        async def async_notify(self, msg: str) -> str:
            return msg

    a = _DummyAdapter("a")
    b = _DummyAdapter("b")
    proxy = CompositeAdapter([a, b], port=_ParallelFastAsyncPort)
    assert await proxy.async_notify("hi") == ["a:hi", "b:hi"]

    bad = _DummyAdapter("bad", fail=True)
    resilient = CompositeAdapter([bad, b], port=_ParallelResilientAsyncPort)
    assert await resilient.async_notify("hi") == "b:hi"

    all_bad = CompositeAdapter(
        [bad, _DummyAdapter("bad2", fail=True)],
        port=_ParallelResilientAsyncPort,
    )
    with pytest.raises(ExceptionGroup, match="All adapters failed"):
        await all_bad.async_notify("hi")

    fast = CompositeAdapter([bad, b], port=_ParallelFastAsyncPort)
    with pytest.raises(RuntimeError, match="async-boom:bad"):
        await fast.async_notify("hi")
