"""Generic flattening ``CompositeAdapter`` runtime proxy.

Notes/Architectural Intent:
    Re-exports port-level consolidators and decorators from
    ``hexastack_core.ports.composite`` while keeping the dynamic fan-out proxy
    in ``infra/`` so ports remain free of infrastructure dependencies.
    Supports sequential, short-circuiting fallback, and parallel execution modes.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any, cast

from hexastack_core.ports.composite import (
    CompositeConfigurationError,
    Consolidator,
    ExecutionMode,
    StopPredicate,
    all_true,
    any_true,
    concat_lists,
    consolidate,
    first_non_none,
    get_consolidator,
    get_consolidators,
    get_execution_mode,
    get_fail_fast,
    get_stop_predicate,
    ignore_results,
    is_single_adapter_only,
    last_result,
    merge_dicts,
    register_consolidator,
    single_adapter_only,
)


def _flatten_adapters(adapters: Sequence[Any]) -> tuple[Any, ...]:
    """Flatten any nested ``CompositeAdapter`` instances in registration order."""
    flat: list[Any] = []
    for adapter in adapters:
        if isinstance(adapter, CompositeAdapter):
            flat.extend(adapter.adapters)
        else:
            flat.append(adapter)
    return tuple(flat)


def _finalize_results(
    name: str,
    results: list[Any],
    errors: list[Exception],
    consolidator: Consolidator,
) -> Any:
    """Raise ``ExceptionGroup`` if every adapter failed, else consolidate results."""
    if errors and not results:
        raise ExceptionGroup(
            f"All adapters failed in CompositeAdapter.{name}",
            errors,
        )
    return consolidator(results)


class CompositeAdapter:
    """Generic proxy delegating sync and async calls across ordered adapters.

    Notes/Architectural Intent:
        Wraps two or more adapters sharing a port interface, automatically
        flattening nested composites so registering A, B, and C yields
        ``(A, B, C)`` rather than nested wrappers. Executes in registration
        order (sequential or short-circuiting) or concurrently (parallel) while
        still passing results to consolidators in registration order.
    """

    def __init__(
        self,
        adapters: Sequence[Any],
        *,
        port: type | None = None,
    ) -> None:
        """Initialize a ``CompositeAdapter``.

        Args:
            adapters: Ordered sequence of concrete adapter instances (or nested
                ``CompositeAdapter`` instances, which are flattened automatically).
            port: Optional port class whose declared consolidators, execution
                modes, and ``fail_fast`` policies govern dispatch. Customize
                contracts on the port via ``@consolidate(...)`` or
                ``register_consolidator(...)``.

        Raises:
            ValueError: If ``adapters`` is empty.
        """
        flat = _flatten_adapters(adapters)
        if not flat:
            msg = "CompositeAdapter requires at least one adapter."
            raise ValueError(msg)
        self._adapters: tuple[Any, ...] = flat
        self._port: type | None = port

    @property
    def adapters(self) -> tuple[Any, ...]:
        """Return the flattened tuple of wrapped adapters in registration order.

        Returns:
            Ordered tuple of concrete adapter instances.
        """
        return self._adapters

    def _is_async_method(self, name: str) -> bool:
        """Detect whether ``name`` is a coroutine method on the port or adapters."""
        for candidate in (self._port, *self._adapters):
            if candidate is None:
                continue
            attr = getattr(candidate, name, None)
            if attr is not None and inspect.iscoroutinefunction(attr):
                return True
        return False

    def _build_async_sequential(
        self,
        name: str,
        consolidator: Consolidator,
        stop_predicate: StopPredicate | None,
        fail_fast: bool,
    ) -> Callable[..., Any]:
        adapters = self._adapters

        async def _dispatch(*args: Any, **kwargs: Any) -> Any:
            results: list[Any] = []
            errors: list[Exception] = []
            for adapter in adapters:
                method = getattr(adapter, name)
                try:
                    value = await method(*args, **kwargs)
                    results.append(value)
                except Exception as exc:
                    if fail_fast:
                        raise
                    errors.append(exc)
                    continue
                if stop_predicate is not None and stop_predicate(value):
                    break
            return _finalize_results(name, results, errors, consolidator)

        return _dispatch

    def _build_async_parallel(
        self,
        name: str,
        consolidator: Consolidator,
        fail_fast: bool,
    ) -> Callable[..., Any]:
        adapters = self._adapters

        async def _dispatch(*args: Any, **kwargs: Any) -> Any:
            coros = [getattr(adapter, name)(*args, **kwargs) for adapter in adapters]
            if fail_fast:
                results = list(await asyncio.gather(*coros))
                return consolidator(results)
            outcomes = await asyncio.gather(*coros, return_exceptions=True)
            results = []
            errors: list[Exception] = []
            for outcome in outcomes:
                if isinstance(outcome, Exception):
                    errors.append(outcome)
                elif isinstance(outcome, BaseException):
                    raise outcome
                else:
                    results.append(outcome)
            return _finalize_results(name, results, errors, consolidator)

        return _dispatch

    def _build_sync_sequential(
        self,
        name: str,
        consolidator: Consolidator,
        stop_predicate: StopPredicate | None,
        fail_fast: bool,
    ) -> Callable[..., Any]:
        adapters = self._adapters

        def _dispatch(*args: Any, **kwargs: Any) -> Any:
            results: list[Any] = []
            errors: list[Exception] = []
            for adapter in adapters:
                method = getattr(adapter, name)
                try:
                    value = method(*args, **kwargs)
                    results.append(value)
                except Exception as exc:
                    if fail_fast:
                        raise
                    errors.append(exc)
                    continue
                if stop_predicate is not None and stop_predicate(value):
                    break
            return _finalize_results(name, results, errors, consolidator)

        return _dispatch

    def _build_sync_parallel(
        self,
        name: str,
        consolidator: Consolidator,
        fail_fast: bool,
    ) -> Callable[..., Any]:
        adapters = self._adapters

        def _dispatch(*args: Any, **kwargs: Any) -> Any:
            results: list[Any] = []
            errors: list[Exception] = []
            with ThreadPoolExecutor(max_workers=len(adapters)) as executor:
                futures = [
                    executor.submit(getattr(adapter, name), *args, **kwargs)
                    for adapter in adapters
                ]
                for future in futures:
                    try:
                        results.append(future.result())
                    except Exception as exc:
                        if fail_fast:
                            raise
                        errors.append(exc)
            return _finalize_results(name, results, errors, consolidator)

        return _dispatch

    def __getattr__(self, name: str) -> Any:
        """Resolve a method or attribute across the wrapped adapters.

        Args:
            name: Attribute or method name accessed on the proxy.

        Returns:
            Sync or async fan-out wrapper callable for method attributes, or
            the first adapter's attribute value for non-callable attributes.

        Raises:
            AttributeError: If none of the adapters exposes ``name``.
        """
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)

        first_attr = getattr(self._adapters[0], name)
        if not callable(first_attr):
            return first_attr

        consolidator = get_consolidator(self._port, name) or last_result
        mode = get_execution_mode(self._port, name)
        fail_fast = get_fail_fast(self._port, name)
        stop_predicate = (
            get_stop_predicate(self._port, name, consolidator)
            if mode is ExecutionMode.SHORT_CIRCUIT
            else None
        )
        is_async = self._is_async_method(name)
        if mode is ExecutionMode.PARALLEL:
            return (
                self._build_async_parallel(name, consolidator, fail_fast)
                if is_async
                else self._build_sync_parallel(name, consolidator, fail_fast)
            )
        return (
            self._build_async_sequential(name, consolidator, stop_predicate, fail_fast)
            if is_async
            else self._build_sync_sequential(
                name, consolidator, stop_predicate, fail_fast
            )
        )


def compose_adapters[T](
    adapters: Sequence[T],
    *,
    port: type[T] | None = None,
) -> T:
    """Create a statically typed ``CompositeAdapter`` facade for ``port``.

    Args:
        adapters: Ordered sequence of adapters implementing ``T``.
        port: Optional port class providing the composite contract.

    Returns:
        ``CompositeAdapter`` instance typed as ``T``.

    Notes/Architectural Intent:
        Provides ergonomic static typing for callers under ``ty`` / ``mypy``
        without duplicating dynamic proxy code.
    """
    return cast(
        "T",
        CompositeAdapter(adapters, port=port),
    )


__all__ = [
    "all_true",
    "any_true",
    "compose_adapters",
    "CompositeAdapter",
    "CompositeConfigurationError",
    "concat_lists",
    "consolidate",
    "Consolidator",
    "ExecutionMode",
    "first_non_none",
    "get_consolidator",
    "get_consolidators",
    "get_execution_mode",
    "get_fail_fast",
    "get_stop_predicate",
    "ignore_results",
    "is_single_adapter_only",
    "last_result",
    "merge_dicts",
    "register_consolidator",
    "single_adapter_only",
    "StopPredicate",
]
