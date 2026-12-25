"""Port-level consolidators, ``@consolidate``, and ``@single_adapter_only`` markers.

Notes/Architectural Intent:
    Lives in ``ports/`` rather than ``infra/`` so port ABCs and Protocols can
    declare their compositing and consolidation contracts directly without
    violating hexagonal layer boundaries (``infra -> adapters -> ports -> domain``).
    Runtime fan-out execution stays in ``hexastack_core.infra.composite``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from enum import StrEnum
from typing import TypeAlias, TypeVar

from hexastack_core.exceptions import HexastackError

Consolidator: TypeAlias = Callable[[Sequence[object]], object]
StopPredicate: TypeAlias = Callable[[object], bool]
_F = TypeVar("_F", bound=Callable[..., object])


class ExecutionMode(StrEnum):
    """Execution strategy for composited port methods.

    Notes/Architectural Intent:
        Declared per method on ``@consolidate(...)`` so ports express whether
        multi-adapter calls should run sequentially, short-circuit on the first
        matching hit, or fan out concurrently.
    """

    SEQUENTIAL = "sequential"
    SHORT_CIRCUIT = "short_circuit"
    PARALLEL = "parallel"


class CompositeConfigurationError(TypeError, HexastackError):
    """Exception raised when a port or composite adapter configuration is invalid.

    Notes/Architectural Intent:
        Dual-inherits from ``TypeError`` and ``HexastackError`` (matching
        ``MissingDependencyError``) so both standard Python exception handlers
        and framework-level error handlers catch configuration contradictions.
    """


_SINGLE_ADAPTER_ATTR = "_hexastack_single_adapter_only"
_CONSOLIDATORS_ATTR = "_hexastack_consolidators"
_EXECUTION_MODES_ATTR = "_hexastack_execution_modes"
_FAIL_FAST_ATTR = "_hexastack_fail_fast_policies"
_STOP_WHEN_ATTR = "_hexastack_stop_when_predicates"
_METHOD_CONSOLIDATOR_ATTR = "_hexastack_consolidator"
_METHOD_EXECUTION_ATTR = "_hexastack_execution_mode"
_METHOD_FAIL_FAST_ATTR = "_hexastack_fail_fast"
_METHOD_STOP_WHEN_ATTR = "_hexastack_stop_when"


def ignore_results(results: Sequence[object]) -> None:
    """Discard all adapter return values and always return ``None``.

    Args:
        results: Ordered sequence of adapter return values (ignored).

    Returns:
        Always ``None``.

    Notes/Architectural Intent:
        Explicitly marks side-effect-only (``-> None``) broadcast methods such
        as logging or metric recording, distinguishing them from methods where
        ``None`` is a meaningful data return value (use ``first_non_none`` or
        ``last_result`` instead).
    """
    _ = results


def first_non_none(results: Sequence[object]) -> object:
    """Return the first non-``None`` result, or ``None`` if all are ``None``.

    Args:
        results: Ordered sequence of adapter return values.

    Returns:
        First element that is not ``None``, otherwise ``None``.

    Notes/Architectural Intent:
        Intended for fallback chains (e.g., cache/config/feature-flag lookups).
    """
    for item in results:
        if item is not None:
            return item
    return None


def last_result(results: Sequence[object]) -> object:
    """Return the final result in registration order, or ``None`` when empty.

    Args:
        results: Ordered sequence of adapter return values.

    Returns:
        Last element of ``results``, or ``None`` if empty.

    Notes/Architectural Intent:
        Default consolidator when no explicit rule is attached to a method.
    """
    if not results:
        return None
    return results[-1]


def all_true(results: Sequence[object]) -> bool:
    """Return ``True`` only if every adapter returned a truthy value.

    Args:
        results: Ordered sequence of adapter return values.

    Returns:
        ``True`` if all results are truthy (or ``results`` is empty).

    Notes/Architectural Intent:
        Intended for unanimous guard/validator ports.
    """
    return all(bool(item) for item in results)


def any_true(results: Sequence[object]) -> bool:
    """Return ``True`` if at least one adapter returned a truthy value.

    Args:
        results: Ordered sequence of adapter return values.

    Returns:
        ``True`` if any result is truthy, otherwise ``False``.

    Notes/Architectural Intent:
        Intended for OR-style authorization, notification, or flag-matching ports.
    """
    return any(bool(item) for item in results)


def merge_dicts(results: Sequence[object]) -> dict[object, object]:
    """Shallow-merge mapping results in registration order (later keys win).

    Args:
        results: Ordered sequence of mapping return values (``None`` entries skipped).

    Returns:
        Combined dictionary.

    Notes/Architectural Intent:
        Intended for metadata, headers, or diagnostic-report fan-out ports.
    """
    merged: dict[object, object] = {}
    for item in results:
        if isinstance(item, Mapping):
            merged.update(item)
    return merged


def concat_lists(results: Sequence[object]) -> list[object]:
    """Concatenate iterable results into a single list in registration order.

    Args:
        results: Ordered sequence of iterable return values (``None`` entries skipped).

    Returns:
        Combined list of items.

    Notes/Architectural Intent:
        Intended for listing, query-aggregation, or collector ports.
    """
    combined: list[object] = []
    for item in results:
        if isinstance(item, Iterable):
            combined.extend(item)
    return combined


def single_adapter_only[C: type](cls: C) -> C:
    """Mark a port class as single-adapter-only (forbids compositing).

    Args:
        cls: Port ABC or Protocol class to guard.

    Returns:
        The decorated class with ``_hexastack_single_adapter_only = True``.

    Raises:
        CompositeConfigurationError: If any method on ``cls`` (including inherited methods)
            defines a ``@consolidate(...)`` decorator or registered consolidator.

    Notes/Architectural Intent:
        Use on ports where fan-out is unsafe (e.g., primary SQL database
        connection, clock, unit of work). Containers must raise
        ``AdapterAlreadyRegisteredError`` even if ``ConflictPolicy.COMPOSITE``
        is requested. Checking consolidators here catches contradictions at
        class-definition time because method decorators execute before ``cls``
        exists.
    """
    existing = get_consolidators(cls)
    if existing:
        names = ", ".join(sorted(existing))
        msg = (
            f"Port '{cls.__name__}' is marked single_adapter_only and cannot "
            f"define consolidators on method(s): {names}."
        )
        raise CompositeConfigurationError(msg)
    setattr(cls, _SINGLE_ADAPTER_ATTR, True)
    return cls


def is_single_adapter_only(port: object) -> bool:
    """Check whether a port class has been marked ``@single_adapter_only``.

    Args:
        port: Port class or registration key to inspect.

    Returns:
        ``True`` if compositing is forbidden for ``port``.

    Notes/Architectural Intent:
        Reads the marker attribute set by ``single_adapter_only``.
    """
    return bool(getattr(port, _SINGLE_ADAPTER_ATTR, False))


def consolidate(  # noqa: UP047
    consolidator: Consolidator,
    *,
    execution: ExecutionMode = ExecutionMode.SEQUENTIAL,
    fail_fast: bool = True,
    stop_when: StopPredicate | None = None,
) -> Callable[[_F], _F]:
    """Attach a result consolidator and execution policy directly to a port method.

    Args:
        consolidator: Callable mapping ``Sequence[R] -> R`` used when multiple
            adapters are composited for this port.
        execution: Strategy controlling sequential, short-circuiting, or
            parallel dispatch across wrapped adapters.
        fail_fast: When ``True`` (default), the first adapter exception aborts
            dispatch immediately. When ``False``, other adapters still run and
            an ``ExceptionGroup`` is raised only if every adapter fails.
        stop_when: Optional predicate used when ``execution`` is
            ``ExecutionMode.SHORT_CIRCUIT`` to stop calling further adapters
            once a matching result is returned. Automatically inferred for
            ``first_non_none``, ``any_true``, and ``all_true`` when omitted.

    Returns:
        Method decorator storing consolidator and execution metadata on the method.

    Notes/Architectural Intent:
        Pairs with ``@single_adapter_only`` (class-level) as the declarative
        method-level counterpart so ports themselves own their consolidation,
        execution, and error-handling rules without requiring an external global
        registry. Works in either order with ``@abstractmethod``.
    """

    def _decorator(method: _F) -> _F:
        setattr(method, _METHOD_CONSOLIDATOR_ATTR, consolidator)
        setattr(method, _METHOD_EXECUTION_ATTR, execution)
        setattr(method, _METHOD_FAIL_FAST_ATTR, fail_fast)
        if stop_when is not None:
            setattr(method, _METHOD_STOP_WHEN_ATTR, stop_when)
        return method

    return _decorator


def _set_port_override(
    port: type,
    attr_name: str,
    method_name: str,
    value: object,
) -> None:
    """Copy-safely store a per-method override value on ``port``."""
    existing = dict(getattr(port, attr_name, {}))
    existing[method_name] = value
    setattr(port, attr_name, existing)


def register_consolidator(
    port: type,
    method_name: str,
    consolidator: Consolidator,
    *,
    execution: ExecutionMode | None = None,
    fail_fast: bool | None = None,
    stop_when: StopPredicate | None = None,
) -> None:
    """Register or override a composite contract for a port method.

    Args:
        port: Port class owning ``method_name``.
        method_name: Public method name on ``port``.
        consolidator: Callable mapping ``Sequence[R] -> R``.
        execution: Optional ``ExecutionMode`` override for ``method_name``.
        fail_fast: Optional ``fail_fast`` policy override for ``method_name``.
        stop_when: Optional short-circuit predicate override for ``method_name``.

    Raises:
        CompositeConfigurationError: If ``port`` is marked ``@single_adapter_only``.

    Notes/Architectural Intent:
        Stores contract overrides directly on the port class in copy-safe dicts
        so subclasses do not mutate parent registrations. Allows downstream
        users to define or customize contracts for ports they do not own,
        keeping ``CompositeAdapter`` free of ad-hoc override parameters.
    """
    if is_single_adapter_only(port):
        msg = (
            f"Port '{port.__name__}' is marked single_adapter_only and cannot "
            f"register a consolidator for '{method_name}'."
        )
        raise CompositeConfigurationError(msg)
    _set_port_override(port, _CONSOLIDATORS_ATTR, method_name, consolidator)
    if execution is not None:
        _set_port_override(port, _EXECUTION_MODES_ATTR, method_name, execution)
    if fail_fast is not None:
        _set_port_override(port, _FAIL_FAST_ATTR, method_name, fail_fast)
    if stop_when is not None:
        _set_port_override(port, _STOP_WHEN_ATTR, method_name, stop_when)


def get_consolidator(
    port: object | None,
    method_name: str,
) -> Consolidator | None:
    """Look up the consolidator for a specific ``(port, method_name)`` pair.

    Args:
        port: Port class or ``None``.
        method_name: Public method name on ``port``.

    Returns:
        The registered ``Consolidator`` callable, or ``None`` if none is defined.

    Notes/Architectural Intent:
        Checks programmatic overrides registered via ``register_consolidator``
        first, then inspects ``@consolidate(...)`` metadata attached directly
        to the port method (inheriting cleanly via ``getattr`` / MRO).
    """
    if port is None:
        return None
    raw = getattr(port, _CONSOLIDATORS_ATTR, None)
    if isinstance(raw, Mapping) and method_name in raw:
        return raw[method_name]
    method = getattr(port, method_name, None)
    if method is None:
        return None
    attached = getattr(method, _METHOD_CONSOLIDATOR_ATTR, None)
    if callable(attached):
        return attached
    return None


def get_execution_mode(
    port: object | None,
    method_name: str,
) -> ExecutionMode:
    """Look up the declared ``ExecutionMode`` for ``(port, method_name)``.

    Args:
        port: Port class or ``None``.
        method_name: Public method name on ``port``.

    Returns:
        Declared ``ExecutionMode``, defaulting to ``ExecutionMode.SEQUENTIAL``.

    Notes/Architectural Intent:
        Checks programmatic overrides from ``register_consolidator`` first,
        then inherits ``@consolidate(...)`` metadata across ``port``'s MRO.
    """
    if port is None:
        return ExecutionMode.SEQUENTIAL
    raw = getattr(port, _EXECUTION_MODES_ATTR, None)
    if isinstance(raw, Mapping) and method_name in raw:
        return raw[method_name]
    method = getattr(port, method_name, None)
    if method is None:
        return ExecutionMode.SEQUENTIAL
    mode = getattr(method, _METHOD_EXECUTION_ATTR, None)
    if isinstance(mode, ExecutionMode):
        return mode
    return ExecutionMode.SEQUENTIAL


def get_fail_fast(
    port: object | None,
    method_name: str,
) -> bool:
    """Look up the declared ``fail_fast`` policy for ``(port, method_name)``.

    Args:
        port: Port class or ``None``.
        method_name: Public method name on ``port``.

    Returns:
        Declared ``fail_fast`` boolean, defaulting to ``True``.

    Notes/Architectural Intent:
        Checks programmatic overrides from ``register_consolidator`` first,
        then inherits ``@consolidate(...)`` metadata across ``port``'s MRO.
    """
    if port is None:
        return True
    raw = getattr(port, _FAIL_FAST_ATTR, None)
    if isinstance(raw, Mapping) and method_name in raw:
        return bool(raw[method_name])
    method = getattr(port, method_name, None)
    if method is None:
        return True
    value = getattr(method, _METHOD_FAIL_FAST_ATTR, None)
    if isinstance(value, bool):
        return value
    return True


def _is_not_none(value: object) -> bool:
    return value is not None


def _is_falsy(value: object) -> bool:
    return not bool(value)


def get_stop_predicate(
    port: object | None,
    method_name: str,
    consolidator: Consolidator,
) -> StopPredicate | None:
    """Resolve the short-circuit stop predicate for ``(port, method_name)``.

    Args:
        port: Port class or ``None``.
        method_name: Public method name on ``port``.
        consolidator: Active consolidator callable for ``method_name``.

    Returns:
        A predicate returning ``True`` when dispatch should stop early, or
        ``None`` if no predicate applies.

    Notes/Architectural Intent:
        Prefers an explicit ``stop_when`` override registered via
        ``register_consolidator``, then ``stop_when`` attached via
        ``@consolidate(...)``, and otherwise infers standard predicates for
        ``first_non_none``, ``any_true``, and ``all_true``.
    """
    if port is not None:
        raw = getattr(port, _STOP_WHEN_ATTR, None)
        if isinstance(raw, Mapping) and method_name in raw:
            return raw[method_name]
        method = getattr(port, method_name, None)
        explicit = getattr(method, _METHOD_STOP_WHEN_ATTR, None)
        if callable(explicit):
            return explicit
    if consolidator is first_non_none:
        return _is_not_none
    if consolidator is any_true:
        return bool
    if consolidator is all_true:
        return _is_falsy
    return None


def get_consolidators(port: object | None) -> dict[str, Consolidator]:
    """Return a copy of all consolidators attached to ``port``.

    Args:
        port: Port class or ``None``.

    Returns:
        Dict mapping method names to consolidator callables.

    Notes/Architectural Intent:
        Collects ``@consolidate(...)`` method decorators across ``port``'s MRO
        and overlays any programmatic ``register_consolidator`` entries.
    """
    if port is None:
        return {}
    collected: dict[str, Consolidator] = {}
    if isinstance(port, type):
        for cls in reversed(port.__mro__):
            for name, value in vars(cls).items():
                attached = getattr(value, _METHOD_CONSOLIDATOR_ATTR, None)
                if callable(attached):
                    collected[name] = attached
    raw = getattr(port, _CONSOLIDATORS_ATTR, None)
    if isinstance(raw, Mapping):
        collected.update(raw)
    return collected


__all__ = [
    "all_true",
    "any_true",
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
