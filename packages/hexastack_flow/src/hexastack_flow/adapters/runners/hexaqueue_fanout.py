"""In-step parallel fan-out helpers bridging hexastack-flow to hexaqueue-executors.

Notes/Architectural Intent:
    Allows coarse-grained saga/workflow steps to fan out fine-grained item
    processing across a Hexaqueue cluster via ``HexaqueueExecutor`` while
    keeping ``hexaqueue-executors`` strictly optional via ``require_dependency``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from hexastack_core.utils import require_dependency


def create_hexaqueue_executor(
    *,
    cluster_url: str = "http://localhost:8000",
    pool: str | None = None,
    team_id: str | None = None,
    max_workers: int | None = None,
) -> Any:
    """Construct a ``HexaqueueExecutor`` for step-level parallel fan-out.

    Args:
        cluster_url: Base URL of the Hexaqueue controller.
        pool: Optional compute pool name.
        team_id: Optional team identifier for ``TEAM``-scoped execution.
        max_workers: Optional concurrency hint.

    Returns:
        Configured ``hexaqueue_executors.HexaqueueExecutor`` instance.

    Raises:
        ImportError: If ``hexaqueue-executors`` is not installed.
    """
    executors = require_dependency(
        "hexaqueue_executors",
        extra="hexaqueue",
        package="hexastack-flow",
        feature_name="HexaqueueExecutor step fan-out",
    )
    return executors.HexaqueueExecutor(
        cluster_url=cluster_url,
        pool=pool,
        team_id=team_id,
        max_workers=max_workers,
    )


def fan_out_step[T, R](
    fn: Callable[[T], R],
    items: Iterable[T],
    *,
    executor: Any | None = None,
    cluster_url: str = "http://localhost:8000",
    pool: str | None = None,
    team_id: str | None = None,
    max_workers: int | None = None,
) -> list[R]:
    """Map ``fn`` over ``items`` using a ``HexaqueueExecutor`` (or injected executor).

    Args:
        fn: Callable applied to each item.
        items: Input batch items to fan out across workers.
        executor: Optional pre-created ``concurrent.futures.Executor``.
        cluster_url: Controller URL when constructing a default ``HexaqueueExecutor``.
        pool: Optional compute pool name.
        team_id: Optional team identifier.
        max_workers: Optional concurrency hint.

    Returns:
        Ordered list of results matching ``items``.
    """
    batch = list(items)
    if not batch:
        return []
    if executor is not None:
        return list(executor.map(fn, batch))
    with create_hexaqueue_executor(
        cluster_url=cluster_url,
        pool=pool,
        team_id=team_id,
        max_workers=max_workers,
    ) as hq_exec:
        return list(hq_exec.map(fn, batch))


__all__ = [
    "create_hexaqueue_executor",
    "fan_out_step",
]
