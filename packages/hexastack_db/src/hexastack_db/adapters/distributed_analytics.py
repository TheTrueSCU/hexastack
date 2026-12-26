"""Distributed columnar analytics adapter bridging PolarsProjectionPort to Hexaqueue.

Notes/Architectural Intent:
    Offloads analytical SQL queries from local in-process execution to
    ``hexaqueue-executors`` (DuckDB/Polars) while preserving the exact
    ``PolarsProjectionPort`` contract so CQRS query handlers stay unchanged
    (ADR-003 Protocol Neutrality). Loads ``hexaqueue_executors`` lazily via
    ``require_dependency``.
"""

from __future__ import annotations

import asyncio
import io
import time
from typing import TYPE_CHECKING, Any, cast

from hexastack_core.utils import require_dependency
from hexastack_db.domain.analytics import (
    ColumnarExportFormat,
    ColumnarExportResult,
    ColumnarProjectionMetadata,
)
from hexastack_db.domain.exceptions import ColumnarQueryError
from hexastack_db.ports.analytics import PolarsProjectionPort

if TYPE_CHECKING:
    from collections.abc import Sequence

    import polars as pl
    import pyarrow as pa


class DistributedAnalyticsAdapter(PolarsProjectionPort):
    """``PolarsProjectionPort`` adapter executing queries via ``hexaqueue-executors``."""

    def __init__(
        self,
        *,
        cluster_url: str = "http://localhost:8000",
        pool: str | None = None,
        team_id: str | None = None,
        partitions: int | None = None,
        sources: Sequence[str] | None = None,
        duckdb_executor: Any | None = None,
    ) -> None:
        """Initialize the distributed analytics adapter.

        Args:
            cluster_url: Base URL of the Hexaqueue controller.
            pool: Optional compute pool name.
            team_id: Optional team identifier for ``TEAM``-scoped execution.
            partitions: Optional partition count for sharded scans.
            sources: Optional sequence of Parquet/Arrow file paths to shard.
            duckdb_executor: Optional pre-configured ``HexaqueueDuckDBExecutor``.
        """
        self._cluster_url = cluster_url
        self._pool = pool
        self._team_id = team_id
        self._partitions = partitions
        self._sources = tuple(sources) if sources is not None else None
        self._duckdb_executor = duckdb_executor

    def _get_executor(self) -> Any:
        if self._duckdb_executor is not None:
            return self._duckdb_executor
        executors = require_dependency(
            "hexaqueue_executors",
            extra="hexaqueue",
            package="hexastack-db",
            feature_name="DistributedAnalyticsAdapter",
        )
        self._duckdb_executor = executors.HexaqueueDuckDBExecutor(
            cluster_url=self._cluster_url,
            pool=self._pool,
            team_id=self._team_id,
        )
        return self._duckdb_executor

    def _run_rows(self, query: str) -> list[dict[str, Any]]:
        try:
            executor = self._get_executor()
            rows = executor.query(
                query,
                sources=self._sources,
                partitions=self._partitions,
            )
            return list(rows)
        except Exception as exc:
            if isinstance(exc, (ColumnarQueryError, ImportError)):
                raise
            raise ColumnarQueryError(
                f"Distributed analytics query failed: {exc}"
            ) from exc

    def execute_polars(
        self,
        query: str,
        params: Sequence[object] | dict[str, object] | None = None,
    ) -> pl.DataFrame:
        """Execute a distributed SQL query and return a Polars DataFrame.

        Args:
            query: SQL query string.
            params: Unused placeholder for ``PolarsProjectionPort`` compatibility.

        Returns:
            Polars DataFrame containing the query results.

        Raises:
            ColumnarQueryError: If remote execution or materialization fails.
        """
        pl_mod = require_dependency(
            "polars",
            extra="analytics",
            package="hexastack-db",
            feature_name="DistributedAnalyticsAdapter",
        )
        rows = self._run_rows(query)
        return pl_mod.DataFrame(rows) if rows else pl_mod.DataFrame()

    async def execute_polars_async(
        self,
        query: str,
        params: Sequence[object] | dict[str, object] | None = None,
    ) -> pl.DataFrame:
        """Asynchronously execute a distributed SQL query into a Polars DataFrame."""
        return await asyncio.to_thread(self.execute_polars, query, params)

    def execute_arrow(
        self,
        query: str,
        params: Sequence[object] | dict[str, object] | None = None,
    ) -> pa.Table:
        """Execute a distributed SQL query and return an Apache Arrow Table.

        Args:
            query: SQL query string.
            params: Unused placeholder for ``PolarsProjectionPort`` compatibility.

        Returns:
            Apache Arrow Table containing the query results.

        Raises:
            ColumnarQueryError: If remote execution or Arrow conversion fails.
        """
        pa_mod = require_dependency(
            "pyarrow",
            extra="analytics",
            package="hexastack-db",
            feature_name="DistributedAnalyticsAdapter",
        )
        rows = self._run_rows(query)
        return pa_mod.Table.from_pylist(rows) if rows else pa_mod.table({})

    async def execute_arrow_async(
        self,
        query: str,
        params: Sequence[object] | dict[str, object] | None = None,
    ) -> pa.Table:
        """Asynchronously execute a distributed SQL query into an Arrow Table."""
        return await asyncio.to_thread(self.execute_arrow, query, params)

    def export(
        self,
        query: str,
        format: ColumnarExportFormat = "parquet",
        params: Sequence[object] | dict[str, object] | None = None,
        compression: str = "zstd",
    ) -> ColumnarExportResult:
        """Execute a distributed query and serialize results into the requested format.

        Args:
            query: SQL query string.
            format: Target format (``parquet``, ``arrow_ipc``, ``json``, ``csv``).
            params: Unused placeholder for ``PolarsProjectionPort`` compatibility.
            compression: Compression codec for Parquet/IPC.

        Returns:
            ``ColumnarExportResult`` holding serialized bytes and metadata.

        Raises:
            ColumnarQueryError: If query execution or export serialization fails.
        """
        start = time.perf_counter()
        df = self.execute_polars(query, params)
        buf = io.BytesIO()
        if format == "parquet":
            df.write_parquet(buf, compression=cast("Any", compression))
        elif format == "arrow_ipc":
            df.write_ipc_stream(buf)
        elif format == "json":
            df.write_json(buf)
        elif format == "csv":
            df.write_csv(buf)
        else:
            raise ColumnarQueryError(f"Unsupported columnar export format: '{format}'")
        data = buf.getvalue()
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        meta = ColumnarProjectionMetadata(
            num_rows=df.height,
            num_columns=df.width,
            column_names=tuple(df.columns),
            byte_size=len(data),
            execution_time_ms=elapsed_ms,
        )
        return ColumnarExportResult(data=data, format=format, metadata=meta)

    async def export_async(
        self,
        query: str,
        format: ColumnarExportFormat = "parquet",
        params: Sequence[object] | dict[str, object] | None = None,
        compression: str = "zstd",
    ) -> ColumnarExportResult:
        """Asynchronously execute and serialize a distributed columnar export."""
        return await asyncio.to_thread(
            self.export,
            query,
            format=format,
            params=params,
            compression=compression,
        )


__all__ = [
    "DistributedAnalyticsAdapter",
]
