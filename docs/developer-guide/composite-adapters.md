# Composite Adapters & Registration Conflict Policies

`hexastack-core` provides declarative port-level compositing contracts and container conflict-resolution policies so applications can:

1. **Prevent silent clobbering** of critical singleton ports (databases, clocks, units of work, JWT signers).
2. **Eliminate boilerplate `Composite<Port>Adapter` classes** for uniform fan-out ports (notifications, logging, metrics).
3. **Keep ports owning their own consolidation rules** without a separate global registry or violating hexagonal boundaries.

See [ADR-021](../decisions.md#adr-021-smart-composite-adapter-registration-conflict-policy-conflictpolicy) for the architectural decision record.

---

## 1. Layer Placement

| Layer | Module | Contents |
|---|---|---|
| **Ports** | `hexastack_core.ports.composite` | `Consolidator`, `StopPredicate`, `ExecutionMode`, `CompositeConfigurationError`, built-in consolidators, `@consolidate`, `@single_adapter_only`, `is_single_adapter_only`, `register_consolidator`, `get_consolidator`, `get_consolidators`, `get_execution_mode`, `get_fail_fast`, `get_stop_predicate` |
| **Ports** | `hexastack_core.ports.container` | `ConflictPolicy` (`REPLACE`, `RAISE`, `COMPOSITE`) |
| **Infra** | `hexastack_core.infra.composite` | `CompositeAdapter`, `compose_adapters` (plus re-exports of the port-layer helpers) |
| **Infra** | `hexastack_core.infra.container` | `AdapterAlreadyRegisteredError`, `MicroContainer` `on_conflict` support |

Because `ports/` never imports from `infra/`, port ABCs and Protocols can decorate themselves directly while runtime fan-out stays in `infra/`.

---

## 2. Decorating Ports

### 2.1 Fan-out ports with `@consolidate(fn, execution=...)`

Attach a consolidator — and optionally an `ExecutionMode` — directly to each port method. It works in either order with `@abstractmethod` and inherits cleanly through a class's MRO.

```python
from abc import ABC, abstractmethod

from hexastack_core.ports.composite import (
    ExecutionMode,
    any_true,
    consolidate,
    first_non_none,
    ignore_results,
    merge_dicts,
)


class AlertPort(ABC):
    @abstractmethod
    @consolidate(any_true, execution=ExecutionMode.PARALLEL, fail_fast=False)
    def send(self, message: str) -> bool:
        """Fan out in parallel; continue if one destination fails."""

    @abstractmethod
    @consolidate(first_non_none, execution=ExecutionMode.SHORT_CIRCUIT)
    def lookup(self, key: str) -> str | None:
        """Check adapters in order and stop at the first non-None hit."""

    @abstractmethod
    @consolidate(ignore_results)
    def record_heartbeat(self) -> None:
        """Side-effect-only sequential broadcast; always consolidates to None."""

    @abstractmethod
    @consolidate(merge_dicts)
    def diagnostics(self) -> dict[str, str]:
        """Shallow-merge diagnostic dictionaries in registration order."""
```

| `ExecutionMode` | Behavior |
|---|---|
| `SEQUENTIAL` *(default)* | Calls every adapter in registration order. |
| `SHORT_CIRCUIT` | Calls adapters in order and stops as soon as `stop_when(value)` matches (automatically inferred for `first_non_none`, `any_true`, and `all_true`). |
| `PARALLEL` | Fans out concurrently (`asyncio.gather` for async, `ThreadPoolExecutor` for sync) and still passes results to the consolidator in registration order. |

### 2.2 Single-adapter-only ports with `@single_adapter_only`

Mark ports where fanning out would be unsafe or nonsensical (e.g., `ClockPort`, `UnitOfWorkPort`, primary database connections, JWT signers):

```python
from abc import ABC, abstractmethod

from hexastack_core.ports.composite import single_adapter_only


@single_adapter_only
class ClockPort(ABC):
    @abstractmethod
    def now_utc(self): ...
```

### 2.3 Contradiction Guards (`CompositeConfigurationError`)

Python evaluates method decorators before the enclosing class object exists, so `@consolidate(...)` cannot inspect `@single_adapter_only`. Instead:

- `@single_adapter_only` inspects `get_consolidators(cls)` (including inherited methods) at class-definition time and raises `CompositeConfigurationError` if any consolidator is present.
- `register_consolidator(port, method_name, fn)` raises `CompositeConfigurationError` if `port` is marked `@single_adapter_only`.

`CompositeConfigurationError` dual-inherits from `TypeError` and `HexastackError` (matching `MissingDependencyError`), so handlers catching either exception type will catch it.

### 2.4 Querying & Third-Party Ports

- `get_consolidator(port, method_name) -> Consolidator | None`: checks programmatic overrides first, then `@consolidate(...)` metadata on the method (via `getattr` / MRO).
- `get_consolidators(port) -> dict[str, Consolidator]`: collects all consolidators across `port.__mro__` overlaid with any programmatic registrations.
- `register_consolidator(port, method_name, fn, *, execution=None, fail_fast=None, stop_when=None)`: attaches or overrides any part of a method's contract in copy-safe dicts on `port` (useful for third-party ports you cannot decorate directly, or downstream apps tailoring an existing contract).

---

## 3. Built-in Consolidators

| Helper | Behavior | Typical Use |
|---|---|---|
| `ignore_results` | Discards all adapter return values and always returns `None` | Side-effect-only (`-> None`) broadcasts such as logging or metric recording |
| `first_non_none` | Returns the first result `is not None`, else `None` | Fallback lookup chains |
| `last_result` | Returns the final result in registration order (`None` if empty) | Default fallback when no consolidator is declared |
| `all_true` | Returns `all(bool(r) for r in results)` | Unanimous validators or guards |
| `any_true` | Returns `any(bool(r) for r in results)` | OR-style notifications, checks, or health gates |
| `merge_dicts` | Shallow-merges mappings in registration order (later keys win; skips `None`) | Metadata, headers, diagnostics |
| `concat_lists` | Concatenates iterables in registration order (skips `None`) | Listing or collector aggregation |

Use `ignore_results` explicitly for `-> None` methods so they stay distinct from methods where `None` is a valid data return value.

---

## 4. Using `CompositeAdapter` & `ConflictPolicy`

### 4.1 Direct composition

```python
from hexastack_core.infra.composite import CompositeAdapter, compose_adapters
from hexastack_core.ports.notification import NotificationPort

composite = compose_adapters([slack_notifier, email_notifier], port=NotificationPort)
delivered = composite.notify("Deploy complete", "v0.14.5 is live")
```

- **Flattening**: composing a `CompositeAdapter` with another adapter yields a flat `(A, B, C)` tuple rather than nested wrappers.
- **Ordering**: adapters execute in strict registration order.
- **Sync & async**: coroutine methods are detected automatically on the port or adapters and dispatched with `await`.
- **Error handling**: declared per method via `@consolidate(..., fail_fast=...)` or `register_consolidator(..., fail_fast=...)` (defaults to `True`). `fail_fast=True` propagates the first exception immediately; `fail_fast=False` runs remaining adapters and raises an `ExceptionGroup` only if every adapter fails.
- **Contract resolution**: `CompositeAdapter` reads each method's consolidator, `execution`, `fail_fast`, and `stop_when` directly from the port contract (no constructor override kwargs). Use `register_consolidator(...)` to customize a port contract programmatically.

### 4.2 Container registration with `ConflictPolicy`

`MicroContainer.add_instance`, `add_singleton`, `add_transient`, and `add_scoped` accept keyword-only `on_conflict`:

```python
from hexastack_core.infra.container import MicroContainer
from hexastack_core.ports.container import ConflictPolicy
from hexastack_core.ports.notification import NotificationPort

container = MicroContainer()
container.add_instance(slack_notifier, declared_class=NotificationPort)
container.add_instance(
    email_notifier,
    declared_class=NotificationPort,
    on_conflict=ConflictPolicy.COMPOSITE,
)
```

| Policy | Behavior on duplicate registration |
|---|---|
| `ConflictPolicy.REPLACE` *(default)* | Overwrites the existing binding (backward compatible with `rodi.Container`). |
| `ConflictPolicy.RAISE` | Raises `AdapterAlreadyRegisteredError`. |
| `ConflictPolicy.COMPOSITE` | Wraps existing + new binding in a flattened `CompositeAdapter`, or raises `AdapterAlreadyRegisteredError` if the port is marked `@single_adapter_only`. |

> **Note:** `ContainerPort` keeps its existing method signatures so `rodi.Container` remains statically assignable under `ty`. Pass `on_conflict` directly on `MicroContainer`.

---

## 5. First Batch of Decorated Core Ports

| Port | Contract |
|---|---|
| `NotificationPort` | `@consolidate(any_true, execution=ExecutionMode.PARALLEL, fail_fast=False)` on `notify` |
| `LoggingPort` | `@consolidate(ignore_results, fail_fast=False)` on `critical`, `debug`, `error`, `info`, `warning` |
| `MetricsPort` | `@consolidate(ignore_results, fail_fast=False)` on `increment_counter`, `record_histogram`, `set_gauge`; `_join_metrics_text` (`fail_fast=True`) on `generate_metrics_text` |
| `ClockPort` | `@single_adapter_only` |
| `UnitOfWorkPort` / `AsyncUnitOfWorkPort` | `@single_adapter_only` |

Keep explicit domain-specific composites when orchestration or custom reporting goes beyond uniform method fan-out (for example, building a `CompositeScanReport` with per-engine timings).
