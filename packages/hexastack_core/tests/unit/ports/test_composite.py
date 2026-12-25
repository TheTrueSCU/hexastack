"""Unit tests for hexastack_core.ports.composite decorators and consolidators."""

from __future__ import annotations

import pytest

from hexastack_core.exceptions import HexastackError
from hexastack_core.ports.clock import ClockPort
from hexastack_core.ports.composite import (
    CompositeConfigurationError,
    ExecutionMode,
    all_true,
    any_true,
    concat_lists,
    consolidate,
    first_non_none,
    get_consolidators,
    get_execution_mode,
    get_fail_fast,
    get_stop_predicate,
    ignore_results,
    last_result,
    merge_dicts,
    register_consolidator,
    single_adapter_only,
)


def test_ignore_results_always_returns_none() -> None:
    """Verify ignore_results discards all adapter outputs and returns None."""
    assert ignore_results([]) is None
    assert ignore_results([True, "value", 123]) is None


def test_core_builtin_consolidators() -> None:
    """Verify built-in consolidator helpers behave deterministically."""
    assert first_non_none([None, "a", "b"]) == "a"
    assert last_result(["a", "b"]) == "b"
    assert all_true([True, True]) is True
    assert any_true([False, True]) is True
    assert merge_dicts([{"a": 1}, {"b": 2}]) == {"a": 1, "b": 2}
    assert concat_lists([["a"], ["b"]]) == ["a", "b"]


def test_single_adapter_only_and_register_consolidator_guards() -> None:
    """Verify contradiction errors dual-inherit TypeError and HexastackError."""
    with pytest.raises(CompositeConfigurationError, match="single_adapter_only") as exc:

        @single_adapter_only
        class _BadPort:
            @consolidate(ignore_results)
            def run(self) -> None:
                return None

    assert isinstance(exc.value, TypeError)
    assert isinstance(exc.value, HexastackError)
    assert get_consolidators(None) == {}

    with pytest.raises(CompositeConfigurationError, match="single_adapter_only"):
        register_consolidator(ClockPort, "now_utc", last_result)


def test_execution_mode_and_stop_predicates() -> None:
    """Verify get_execution_mode and get_stop_predicate resolution and defaults."""

    class _SamplePort:
        @consolidate(first_non_none, execution=ExecutionMode.SHORT_CIRCUIT)
        def fetch(self) -> str | None:
            return None

        @consolidate(any_true, execution=ExecutionMode.SHORT_CIRCUIT)
        def exists(self) -> bool:
            return False

        @consolidate(all_true, execution=ExecutionMode.SHORT_CIRCUIT)
        def validate(self) -> bool:
            return True

        @consolidate(
            last_result,
            execution=ExecutionMode.SHORT_CIRCUIT,
            stop_when=lambda v: v == "STOP",
        )
        def custom(self) -> str:
            return ""

        @consolidate(any_true, execution=ExecutionMode.PARALLEL)
        def broadcast(self) -> bool:
            return False

    assert get_execution_mode(None, "fetch") is ExecutionMode.SEQUENTIAL
    assert get_execution_mode(_SamplePort, "missing") is ExecutionMode.SEQUENTIAL
    assert get_execution_mode(_SamplePort, "fetch") is ExecutionMode.SHORT_CIRCUIT
    assert get_execution_mode(_SamplePort, "broadcast") is ExecutionMode.PARALLEL

    assert get_fail_fast(None, "fetch") is True
    assert get_fail_fast(_SamplePort, "missing") is True
    assert get_fail_fast(_SamplePort, "fetch") is True

    fetch_pred = get_stop_predicate(_SamplePort, "fetch", first_non_none)
    assert fetch_pred is not None
    assert fetch_pred(None) is False
    assert fetch_pred("hit") is True

    exists_pred = get_stop_predicate(_SamplePort, "exists", any_true)
    assert exists_pred is not None
    assert exists_pred(False) is False
    assert exists_pred(True) is True

    validate_pred = get_stop_predicate(_SamplePort, "validate", all_true)
    assert validate_pred is not None
    assert validate_pred(True) is False
    assert validate_pred(False) is True

    custom_pred = get_stop_predicate(_SamplePort, "custom", last_result)
    assert custom_pred is not None
    assert custom_pred("ok") is False
    assert custom_pred("STOP") is True

    assert get_stop_predicate(None, "custom", last_result) is None


def test_register_consolidator_overrides_contract_fields() -> None:
    """Verify register_consolidator can customize execution, fail_fast, and stop_when."""

    class _ExternalPort:
        def fetch(self) -> str | None:
            return None

    register_consolidator(
        _ExternalPort,
        "fetch",
        first_non_none,
        execution=ExecutionMode.SHORT_CIRCUIT,
        fail_fast=False,
        stop_when=lambda v: v == "HIT",
    )
    assert get_execution_mode(_ExternalPort, "fetch") is ExecutionMode.SHORT_CIRCUIT
    assert get_fail_fast(_ExternalPort, "fetch") is False
    pred = get_stop_predicate(_ExternalPort, "fetch", first_non_none)
    assert pred is not None
    assert pred("HIT") is True
    assert pred("MISS") is False
