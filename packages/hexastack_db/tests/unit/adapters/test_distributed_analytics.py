"""Unit tests for hexastack_db.adapters.distributed_analytics."""

from __future__ import annotations

import asyncio
import types
from typing import Any
from unittest.mock import patch

import polars as pl
import pyarrow as pa
import pytest

from hexastack_db.adapters.distributed_analytics import DistributedAnalyticsAdapter
from hexastack_db.domain.exceptions import ColumnarQueryError


class _StubDuckDBExecutor:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self._rows = rows

    def query(
        self,
        sql: str,
        *,
        sources: tuple[str, ...] | None = None,
        partitions: int | None = None,
    ) -> list[dict[str, object]]:
        if "FAIL" in sql:
            raise RuntimeError("cluster error")
        return self._rows


def test_distributed_analytics_polars_arrow_and_exports() -> None:
    """Adapter converts executor rows cleanly to Polars, Arrow, and IPC/Parquet/CSV/JSON."""
    rows: list[dict[str, object]] = [{"id": 1, "score": 9.5}, {"id": 2, "score": 7.0}]
    adapter = DistributedAnalyticsAdapter(duckdb_executor=_StubDuckDBExecutor(rows))

    df = adapter.execute_polars("SELECT id, score FROM metrics")
    assert df.height == 2
    assert df["id"].to_list() == [1, 2]

    df_async = asyncio.run(
        adapter.execute_polars_async("SELECT id, score FROM metrics")
    )
    assert df_async.equals(df)

    table = adapter.execute_arrow("SELECT id, score FROM metrics")
    assert isinstance(table, pa.Table)
    assert table.num_rows == 2

    table_async = asyncio.run(
        adapter.execute_arrow_async("SELECT id, score FROM metrics")
    )
    assert table_async.equals(table)

    for fmt in ("parquet", "arrow_ipc", "json", "csv"):
        exported = adapter.export("SELECT id, score FROM metrics", format=fmt)  # type: ignore[arg-type]
        assert exported.format == fmt
        assert exported.metadata.num_rows == 2
        assert (
            exported.metadata.byte_size is not None and exported.metadata.byte_size > 0
        )

    exported_async = asyncio.run(
        adapter.export_async("SELECT id, score FROM metrics", format="arrow_ipc")
    )
    assert exported_async.format == "arrow_ipc"


def test_distributed_analytics_error_handling_and_lazy_import() -> None:
    """Adapter wraps remote errors in ColumnarQueryError and lazy-loads hexaqueue_executors."""
    adapter = DistributedAnalyticsAdapter(duckdb_executor=_StubDuckDBExecutor([]))
    assert adapter.execute_polars("SELECT 1").height == 0
    assert adapter.execute_arrow("SELECT 1").num_rows == 0

    with pytest.raises(ColumnarQueryError, match="cluster error"):
        adapter.execute_polars("FAIL")

    bad_fmt: Any = "xml"
    with pytest.raises(ColumnarQueryError, match="Unsupported"):
        adapter.export("SELECT 1", format=bad_fmt)

    fake_mod = types.SimpleNamespace(
        HexaqueueDuckDBExecutor=lambda **kwargs: _StubDuckDBExecutor([{"v": 42}])
    )
    lazy_adapter = DistributedAnalyticsAdapter(cluster_url="http://hq:8000")
    with patch(
        "hexastack_db.adapters.distributed_analytics.require_dependency",
        side_effect=lambda name, **kw: (
            fake_mod if name == "hexaqueue_executors" else pl
        ),
    ):
        result_df = lazy_adapter.execute_polars("SELECT 42 AS v")
    assert result_df["v"].to_list() == [42]
