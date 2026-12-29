# End-to-End Orchestration Pipeline (`hexaflow` + `hexastack` + `hexaqueue`)

> Walk through an order-processing saga built with **`hexastack-flow`** (powered by **Hexaflow**) that delegates heavy compute work to a **Hexaqueue** cluster while keeping compensating rollbacks and checkpoints strictly inside the service.

## Architecture Overview

```mermaid
flowchart LR
    API["FastAPI Endpoint<br/>(hexastack-fastapi)"] --> CQRS["CommandBus<br/>(hexastack-cqrs)"]
    CQRS --> SAGA["Order Workflow<br/>(hexaflow / hexastack-flow)"]
    SAGA -->|"fanout compute"| HQ["Hexaqueue Cluster<br/>(hexaqueue-workflow)"]
    HQ -->|"outputs / status"| SAGA
    SAGA -->|"on_failure"| COMP["Compensations<br/>(release_inventory, refund)"]
```

## 1. Define the Saga with Compensations

Keep domain state transitions local and deterministic while tagging heavy steps for remote execution:

```python
from hexaflow import RetryPolicy, Workflow

wf = Workflow(name="order_processing", version="1.0.0")


@wf.step("reserve_inventory", on_failure="release_inventory")
def reserve_inventory(ctx) -> dict:
    return {"order_id": ctx.inputs.get("order_id", "ord-1"), "reserved": True}


@wf.step("release_inventory")
def release_inventory(ctx) -> dict:
    return {"released": True}


@wf.step(
    "score_fraud_batch",
    depends_on=["reserve_inventory"],
    retries=RetryPolicy(max_attempts=3, initial_delay_seconds=1.0),
)
def score_fraud_batch(ctx) -> dict:
    # In production, delegate this step via hexastack_flow.adapters.runners.hexaqueue_fanout
    # or hexaqueue-workflow so GPU/CPU scoring runs on remote worker pools.
    return {"risk_score": 0.04, "approved": True}


@wf.step("capture_payment", depends_on=["score_fraud_batch"])
def capture_payment(ctx) -> dict:
    if not ctx.inputs["score_fraud_batch"]["approved"]:
        raise RuntimeError("Order rejected by fraud scoring")
    return {"captured": True}
```

## 2. Delegate Heavy Steps to Hexaqueue

- Use **`hexastack_flow.adapters.runners.hexaqueue_fanout`** to dispatch fanout batches from the workflow without importing cluster SDKs inside domain modules.
- Pair with [**`hexaqueue-workflow`**](https://dopplereffect.us/hexaqueue/packages/) when steps need CAS artifact staging, fair-share queueing, or multi-node scheduling.
- See [**External Execution Bridges**](https://dopplereffect.us/hexaflow/guides/external-execution-bridges/) for the exact orchestrator vs. worker state boundary.

## 3. Run & Verify Crash Recovery

```python
result = wf.run()
print(result.status.value, result.run_id)
```

If `capture_payment` fails or the worker times out, Hexaflow runs compensating steps in reverse topological order and preserves durable checkpoints in SQLite (`hexaflow resume <run_id>`).

## Related Guides

- [Hexaflow Saga Workflows (`hexastack-flow`)](../developer-guide/hexastack-flow.md)
- [Workload Submission & Execution Guide](https://dopplereffect.us/hexaqueue/guides/workload-submission/)
- [External Execution Bridges](https://dopplereffect.us/hexaflow/guides/external-execution-bridges/)
