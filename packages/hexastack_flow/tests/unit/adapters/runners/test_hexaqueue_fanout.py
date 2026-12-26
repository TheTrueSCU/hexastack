"""Unit tests for hexastack_flow.adapters.runners.hexaqueue_fanout."""

from __future__ import annotations

import types
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from hexastack_flow.adapters.runners.hexaqueue_fanout import (
    create_hexaqueue_executor,
    fan_out_step,
)


def test_fan_out_step_with_injected_executor() -> None:
    """fan_out_step maps items cleanly through an injected Executor."""
    assert fan_out_step(lambda x: x * 2, []) == []
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = fan_out_step(lambda x: x * 2, [1, 2, 3], executor=pool)
    assert results == [2, 4, 6]


def test_create_hexaqueue_executor_uses_require_dependency() -> None:
    """create_hexaqueue_executor and default fan_out_step lazy-load hexaqueue_executors."""
    captured: dict[str, object] = {}

    class _FakeExecutor:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

        def __enter__(self) -> _FakeExecutor:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def map(self, fn: Callable[[int], int], items: list[int]) -> list[int]:
            return [fn(x) for x in items]

    fake_mod = types.SimpleNamespace(HexaqueueExecutor=_FakeExecutor)
    with patch(
        "hexastack_flow.adapters.runners.hexaqueue_fanout.require_dependency",
        return_value=fake_mod,
    ):
        inst = create_hexaqueue_executor(cluster_url="http://hq:8000", team_id="core")
        assert isinstance(inst, _FakeExecutor)
        assert captured["cluster_url"] == "http://hq:8000"
        assert captured["team_id"] == "core"

        mapped = fan_out_step(lambda x: x + 10, [1, 2], cluster_url="http://hq:8000")
    assert mapped == [11, 12]
