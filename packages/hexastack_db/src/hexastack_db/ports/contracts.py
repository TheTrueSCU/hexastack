"""Abstract port for validating Arrow and Polars datasets against DataContracts.

Notes/Architectural Intent:
    Decouples domain contract definitions from concrete validation engines
    (such as Pandera/Polars or native Arrow checks), allowing service boundaries
    and CQRS query handlers to verify streamed batches without hard coupling.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

    import polars as pl
    import pyarrow as pa

    from hexastack_db.domain.contracts import ContractValidationResult, DataContract


class DataContractValidatorPort(ABC):
    """Abstract port for declarative columnar dataset contract validation.

    Notes/Architectural Intent:
        Implementations validate Apache Arrow Tables, streamed RecordBatches,
        and Polars DataFrames using vectorized operations without row-by-row
        Python iteration overhead.
    """

    @abstractmethod
    def validate_arrow(
        self,
        table: pa.Table,
        contract: DataContract,
    ) -> ContractValidationResult:
        """Validate an Apache Arrow Table against a DataContract.

        Args:
            table: Apache Arrow Table to inspect.
            contract: Declarative DataContract specification.

        Returns:
            ContractValidationResult detailing validity and violations.
        """

    @abstractmethod
    def validate_record_batches(
        self,
        batches: Iterable[pa.RecordBatch],
        contract: DataContract,
    ) -> ContractValidationResult:
        """Validate a stream of Arrow RecordBatches against a DataContract.

        Args:
            batches: Iterable of Arrow RecordBatches.
            contract: Declarative DataContract specification.

        Returns:
            Aggregated ContractValidationResult across all batches.
        """

    @abstractmethod
    def validate_polars(
        self,
        df: pl.DataFrame,
        contract: DataContract,
    ) -> ContractValidationResult:
        """Validate a Polars DataFrame against a DataContract.

        Args:
            df: Polars DataFrame to inspect.
            contract: Declarative DataContract specification.

        Returns:
            ContractValidationResult detailing validity and violations.
        """

    @abstractmethod
    def from_arrow_schema(
        self,
        schema: pa.Schema,
        *,
        name: str,
        version: str = "1.0.0",
        strict: bool = True,
    ) -> DataContract:
        """Infer a DataContract from an Apache Arrow Schema.

        Args:
            schema: Arrow Schema instance.
            name: Contract identifier.
            version: Semantic version string.
            strict: Whether unexpected extra columns should be rejected.

        Returns:
            Derived DataContract instance.
        """

    @abstractmethod
    def from_polars_schema(
        self,
        schema: pl.Schema,
        *,
        name: str,
        version: str = "1.0.0",
        strict: bool = True,
    ) -> DataContract:
        """Infer a DataContract from a Polars Schema.

        Args:
            schema: Polars Schema instance.
            name: Contract identifier.
            version: Semantic version string.
            strict: Whether unexpected extra columns should be rejected.

        Returns:
            Derived DataContract instance.
        """


__all__ = [
    "DataContractValidatorPort",
]
