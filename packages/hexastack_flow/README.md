![hexastack-flow](../../docs/assets/static/logos/packages/hexastack_flow.png)

# 🌊 `hexastack-flow`

> Hexagonal workflow engine adapter integrating `hexaflow` with Hexastack CQRS, Relational Persistence, and Event Streaming.

[![PyPI: hexastack-flow](https://img.shields.io/pypi/v/hexastack-flow.svg)](https://pypi.org/project/hexastack-flow/)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![Coverage](https://codecov.io/github/TheTrueSCU/hexastack/graph/badge.svg?component=hexastack_flow)](https://codecov.io/github/TheTrueSCU/hexastack)
[![Part of Hexastack](https://img.shields.io/badge/part%20of-hexastack-blueviolet.svg)](https://dopplereffect.us/hexastack/)
[![Powered by Hexaflow](https://img.shields.io/badge/powered%20by-hexaflow-0284c7.svg)](https://dopplereffect.us/hexaflow/)
[![Governed by Hexaqual](https://img.shields.io/badge/governed%20by-hexaqual-10b981.svg)](https://dopplereffect.us/hexaqual/)
[![Tested on Hexaqueue](https://img.shields.io/badge/tested%20on-hexaqueue-blue.svg)](https://dopplereffect.us/hexaqueue/)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](../../LICENSE)

> Part of the [**Hexastack Framework**](https://dopplereffect.us/hexastack/) · Powered by [**Hexaflow**](https://dopplereffect.us/hexaflow/) · Governed by [**Hexaqual**](https://dopplereffect.us/hexaqual/).


---

## 🎯 Architectural Intent

`hexastack-flow` provides first-class hexagonal adapters connecting the lightweight [`hexaflow`](https://pypi.org/project/hexaflow/) workflow engine to Hexastack:

1. **CQRS Bridge**: `CommandStep` and `QueryStep` allow workflow steps to dispatch typed commands and queries directly onto the `CommandBus` and `QueryBus`, inheriting all CQRS middleware (auth, tracing, logging, metrics, retries).
2. **Durable Distributed Sagas**: Workflows natively subsume the Saga pattern by pairing forward command execution stages with compensating rollback stages, backed by durable checkpoints.
3. **Enterprise Persistence**: `SqlAlchemyWorkflowStore` persists workflow execution records and step checkpoints directly to PostgreSQL/SQLite/MySQL within transactional boundaries.
4. **Event Streaming**: Emits domain events (`WorkflowStartedEvent`, `WorkflowStepCompletedEvent`, `WorkflowSuspendedEvent`, `WorkflowCompletedEvent`, `WorkflowAbortedEvent`) wrapped in standard `CloudEventEnvelope`s through `hexastack-events`.
5. **Pluggable Graph Subsystem & Visualizers**: Render workflows directly to Mermaid diagrams (`wf.render("mermaid")`), Graphviz DOT, or terminal ASCII trees with automatic critical path bottleneck detection (`critical_path=True`).
6. **Dry-Run Simulation**: In-memory pre-flight saga validation (`wf.simulate()`) executing pure steps and mocking mutating steps fail-closed with zero external side-effects.
7. **Step Execution Middleware**: Interceptors (`StepMiddlewarePort`) for latency instrumentation, execution logging, and OpenTelemetry distributed tracing cascades.
8. **DevTools Visualizer**: Backing engine for NiceGUI reactive DAG monitoring, orientation toggling, and step highlighting.

---

## 🔄 Implementing the Saga Pattern as a Workflow

Historically, the **Saga Pattern** structures a distributed business transaction across multiple microservices or bounded contexts as a sequence of local transactions:
- **Forward transactions**: $T_1, T_2, \dots, T_n$
- **Compensating transactions**: $C_{k-1}, \dots, C_1$ executed in reverse (LIFO) order if step $k$ fails.

In `hexastack-flow`, you do **not** need a separate, restricted saga engine. A Saga is simply a workflow DAG that dispatches CQRS commands and executes compensating commands on failure.

### Example: Trip Booking Saga with CQRS & Hexaflow

```python
from hexaflow import Workflow
from hexastack_cqrs.ports.buses import CommandBusPort
from hexastack_flow.adapters.cqrs.runner import CqrsWorkflowRunner
from hexastack_flow.adapters.cqrs.steps import as_command_step

# 1. Define CQRS commands for forward actions & compensations
from my_domain.commands import (
    BookFlightCommand,
    CancelFlightCommand,
    BookHotelCommand,
    CancelHotelCommand,
    ChargePaymentCommand,
)


def build_trip_booking_workflow(bus: CommandBusPort, customer_id: str) -> Workflow:
    """Construct a durable distributed saga as a hexaflow Workflow."""
    workflow = (
        Workflow("trip-booking-saga")
        # Step 1: Reserve Flight
        .stage(
            "flight",
            as_command_step(
                lambda ctx: BookFlightCommand(
                    customer_id=customer_id, destination="JFK"
                ),
                bus,
                name="book_flight",
            ),
        )
        # Step 2: Reserve Hotel (runs after flight is confirmed)
        .stage(
            "hotel",
            as_command_step(
                lambda ctx: BookHotelCommand(
                    customer_id=customer_id, room_type="deluxe"
                ),
                bus,
                name="book_hotel",
            ),
            depends_on=["flight"],
        )
        # Step 3: Process Payment
        .stage(
            "payment",
            as_command_step(
                lambda ctx: ChargePaymentCommand(
                    customer_id=customer_id, amount_cents=50000
                ),
                bus,
                name="charge_payment",
            ),
            depends_on=["hotel"],
        )
    )
    return workflow


# 2. Execute via CqrsWorkflowRunner (with durable DB checkpoints)
runner = CqrsWorkflowRunner(engine=engine)
result = await runner.run(workflow.build())
```

### Why Workflows are Superior to Linear Sagas

| Feature | Legacy In-Memory Saga | `hexastack-flow` Workflow |
|---|---|---|
| **Execution Topologies** | Strictly sequential ($T_1 \to T_2 \to T_3$) | **Arbitrary DAGs** (e.g. reserve Flight & Hotel in parallel) |
| **Crash Recovery** | In-memory only (lost if process restarts) | **Durable Checkpoints** (`SqlAlchemyWorkflowStore`) |
| **Step Retries** | Manual loop or fail immediately | **Configurable `RetryPolicy`** (exponential backoff, jitter) |
| **Observability** | Console logs | **CloudEvents** (`WorkflowStepCompletedEvent`) + OTel spans |
| **Human-in-the-Loop** | Not supported | **Pause / Resume** (`engine.suspend()`, `engine.resume()`) |

---

## 📦 Installation

```bash
pip install hexastack[flow]
```

Or standalone:

```bash
pip install hexastack-flow
```

---

## ⚡ In-Step Parallel Fan-Out (`hexaqueue-executors`)

Individual workflow or saga steps can fan out item batches across a Hexaqueue cluster using `fan_out_step()` or `create_hexaqueue_executor()` (loaded lazily via `require_dependency`):

```python
from hexastack_flow.adapters.runners import create_hexaqueue_executor, fan_out_step

# Quick one-call fan-out (creates & closes HexaqueueExecutor automatically)
results = fan_out_step(
    process_invoice,
    invoices,
    cluster_url="http://localhost:8000",
    team_id="billing",
)

# Or reuse an injected executor (e.g. ThreadPoolExecutor in local tests)
with create_hexaqueue_executor(cluster_url="http://localhost:8000") as executor:
    results = fan_out_step(process_invoice, invoices, executor=executor)
```

---

## 📄 License

Apache 2.0
