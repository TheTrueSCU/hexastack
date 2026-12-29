# Hexaflow Saga Workflows (`hexastack-flow`)

> Integrate [**Hexaflow**](https://dopplereffect.us/hexaflow/) DAG workflows and compensating sagas into Hexastack's CQRS buses, relational persistence, and event streaming.

## Installation

```bash
uv add "hexastack[flow]"
# or directly:
uv add hexastack-flow
```

## Key Adapters

- **CQRS Step Bridges (`CommandStep`, `QueryStep`)**: Dispatch typed commands and queries directly onto Hexastack's `CommandBus` and `QueryBus`, inheriting auth, tracing, logging, metrics, and retry middleware.
- **Distributed Fanout Runner (`hexastack_flow.adapters.runners.hexaqueue_fanout`)**: Offload DAG fanout steps onto a [**Hexaqueue**](https://dopplereffect.us/hexaqueue/) cluster while keeping checkpointing and saga compensations inside the orchestrator (see [ADR-006](../decisions.md)).
- **Persistence & Checkpoints**: Pair Hexaflow's `SqliteStateStore` or a Hexastack DB-backed state store for crash-resumable execution.

## Minimal Saga Pattern

```python
from hexaflow import Workflow

saga = Workflow(name="order_fulfillment", version="1.0.0")


@saga.step("reserve_inventory", on_failure="release_inventory")
def reserve_inventory(ctx) -> dict:
    return {"reservation_id": "res_123"}


@saga.step("charge_payment", depends_on=["reserve_inventory"])
def charge_payment(ctx) -> dict:
    return {"payment_id": "pay_456"}
```

For full runnable saga examples, see the [Saga Trip Booking Tutorial](../tutorials/trip-booking.md) and the [End-to-End Orchestration Pipeline Tutorial](../tutorials/orchestration-pipeline.md).
