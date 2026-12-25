"""Columnar data contract validator adapter for Arrow and Polars datasets.

Notes/Architectural Intent:
    Implements vectorized validation for Apache Arrow Tables, RecordBatch streams,
    and Polars DataFrames against declarative ``DataContract`` specifications.
    Integrates with ``pandera[polars]`` when installed and provides a native
    vectorized Polars/Arrow fallback so core contract verification remains
    functional without hard-requiring optional dependencies.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from hexastack_core.utils.imports import optional_dependency
from hexastack_db.domain.contracts import (
    ContractValidationResult,
    ContractViolation,
    DataContract,
    FieldContract,
)
from hexastack_db.ports.contracts import DataContractValidatorPort

if TYPE_CHECKING:
    from collections.abc import Iterable

    import polars as pl
    import pyarrow as pa
    from hypothesis import strategies as st


def _arrow_type_to_token(arrow_type: object) -> str:
    """Map a PyArrow DataType to a canonical contract dtype token."""
    return str(arrow_type).strip().lower()


def _polars_dtype_to_token(pl_dtype: object) -> str:
    """Map a Polars DataType to a canonical contract dtype token."""
    return str(pl_dtype).strip().lower()


def _load_pandera_polars() -> Any | None:
    """Lazily import ``pandera.polars`` if available in the environment."""
    return optional_dependency("pandera.polars")


def _token_to_polars_dtype(token: str) -> Any:
    """Resolve a canonical contract dtype token into a Polars DataType."""
    import polars as pl

    mapping: dict[str, Any] = {
        "int8": pl.Int8,
        "int16": pl.Int16,
        "int32": pl.Int32,
        "int64": pl.Int64,
        "uint8": pl.UInt8,
        "uint16": pl.UInt16,
        "uint32": pl.UInt32,
        "uint64": pl.UInt64,
        "float32": pl.Float32,
        "float64": pl.Float64,
        "utf8": pl.String,
        "string": pl.String,
        "boolean": pl.Boolean,
        "bool": pl.Boolean,
        "binary": pl.Binary,
        "date": pl.Date,
    }
    if token not in mapping:
        raise ValueError(f"Unsupported dtype token for Polars conversion: '{token}'")
    return mapping[token]


def _check_nullability(
    series: pl.Series,
    field_contract: FieldContract,
) -> list[ContractViolation]:
    """Verify non-nullability constraint on a column series."""
    if field_contract.nullable:
        return []
    null_count = int(series.null_count())
    if null_count <= 0:
        return []
    name = field_contract.name
    return [
        ContractViolation(
            field_name=name,
            rule="nullable",
            message=f"Field '{name}' contains {null_count} null value(s).",
            count=null_count,
        )
    ]


def _check_uniqueness(
    series: pl.Series,
    field_contract: FieldContract,
    row_count: int,
) -> list[ContractViolation]:
    """Verify uniqueness constraint on non-null values in a column series."""
    if not field_contract.unique or row_count == 0:
        return []
    non_null = series.drop_nulls()
    dup_count = int(non_null.len() - non_null.n_unique())
    if dup_count <= 0:
        return []
    name = field_contract.name
    return [
        ContractViolation(
            field_name=name,
            rule="unique",
            message=f"Field '{name}' contains {dup_count} duplicate value(s).",
            count=dup_count,
        )
    ]


def _check_bounds(
    df: pl.DataFrame,
    series: pl.Series,
    field_contract: FieldContract,
) -> list[ContractViolation]:
    """Verify numeric min/max value bounds using vectorized Polars expressions."""
    import polars as pl

    if (
        (field_contract.min_value is None and field_contract.max_value is None)
        or df.height == 0
        or not series.dtype.is_numeric()
    ):
        return []

    violations: list[ContractViolation] = []
    name = field_contract.name
    if field_contract.min_value is not None:
        below = int(
            df.select((pl.col(name) < field_contract.min_value).sum()).item() or 0
        )
        if below > 0:
            violations.append(
                ContractViolation(
                    field_name=name,
                    rule="min_value",
                    message=(
                        f"Field '{name}' has {below} value(s) below "
                        f"min_value={field_contract.min_value}."
                    ),
                    count=below,
                )
            )
    if field_contract.max_value is not None:
        above = int(
            df.select((pl.col(name) > field_contract.max_value).sum()).item() or 0
        )
        if above > 0:
            violations.append(
                ContractViolation(
                    field_name=name,
                    rule="max_value",
                    message=(
                        f"Field '{name}' has {above} value(s) above "
                        f"max_value={field_contract.max_value}."
                    ),
                    count=above,
                )
            )
    return violations


def _validate_polars_field(
    df: pl.DataFrame,
    field_contract: FieldContract,
) -> list[ContractViolation]:
    """Run vectorized checks for a single column inside a Polars DataFrame."""
    name = field_contract.name
    series = df.get_column(name)
    actual_dtype = FieldContract(name=name, dtype=str(series.dtype)).canonical_dtype
    expected_dtype = field_contract.canonical_dtype

    if actual_dtype != expected_dtype:
        return [
            ContractViolation(
                field_name=name,
                rule="dtype",
                message=f"Expected dtype '{expected_dtype}', got '{actual_dtype}'.",
            )
        ]

    violations: list[ContractViolation] = []
    violations.extend(_check_nullability(series, field_contract))
    violations.extend(_check_uniqueness(series, field_contract, df.height))
    violations.extend(_check_bounds(df, series, field_contract))
    return violations


def _build_pandera_schema(contract: DataContract) -> Any | None:
    """Build a ``pandera.polars.DataFrameSchema`` when Pandera is installed."""
    pa_pl = _load_pandera_polars()
    if pa_pl is None:
        return None

    columns: dict[str, Any] = {}
    for field_contract in contract.fields:
        checks: list[Any] = []
        if field_contract.min_value is not None:
            checks.append(pa_pl.Check.ge(field_contract.min_value))
        if field_contract.max_value is not None:
            checks.append(pa_pl.Check.le(field_contract.max_value))
        columns[field_contract.name] = pa_pl.Column(
            dtype=_token_to_polars_dtype(field_contract.canonical_dtype),
            nullable=field_contract.nullable,
            unique=field_contract.unique,
            checks=checks,
        )
    return pa_pl.DataFrameSchema(columns=columns, strict=contract.strict)


class ColumnarContractValidator(DataContractValidatorPort):
    """Vectorized contract validator for Apache Arrow and Polars datasets.

    Notes/Architectural Intent:
        Uses ``pandera[polars]`` schema synthesis when available and falls back
        to native vectorized Polars column expressions otherwise. Both paths
        operate strictly on columnar buffers with zero Python row iteration.
    """

    def __init__(self, *, prefer_pandera: bool = True) -> None:
        """Initialize the validator.

        Args:
            prefer_pandera: When True, use ``pandera.polars`` if installed.
        """
        self._prefer_pandera = prefer_pandera

    def validate_polars(
        self,
        df: pl.DataFrame,
        contract: DataContract,
    ) -> ContractValidationResult:
        """Validate a Polars DataFrame against a DataContract.

        Args:
            df: Polars DataFrame to validate.
            contract: Declarative DataContract specification.

        Returns:
            ContractValidationResult reporting validity and violations.
        """
        if self._prefer_pandera:
            schema = _build_pandera_schema(contract)
            if schema is not None:
                return self._validate_with_pandera(df, contract, schema)

        violations: list[ContractViolation] = []
        expected_map = contract.field_map()
        present = set(df.columns)

        for name in expected_map:
            if name not in present:
                violations.append(
                    ContractViolation(
                        field_name=name,
                        rule="missing_column",
                        message=f"Required column '{name}' is missing from dataset.",
                    )
                )

        if contract.strict:
            for name in df.columns:
                if name not in expected_map:
                    violations.append(
                        ContractViolation(
                            field_name=name,
                            rule="unexpected_column",
                            message=f"Unexpected column '{name}' in strict contract.",
                        )
                    )

        for name, field_contract in expected_map.items():
            if name in present:
                violations.extend(_validate_polars_field(df, field_contract))

        return ContractValidationResult(
            contract_name=contract.name,
            contract_version=contract.version,
            valid=len(violations) == 0,
            row_count=df.height,
            violations=tuple(violations),
        )

    def _validate_with_pandera(
        self,
        df: pl.DataFrame,
        contract: DataContract,
        schema: Any,
    ) -> ContractValidationResult:
        """Execute validation through a ``pandera.polars.DataFrameSchema``."""
        try:
            schema.validate(df, lazy=True)
            return ContractValidationResult(
                contract_name=contract.name,
                contract_version=contract.version,
                valid=True,
                row_count=df.height,
                violations=(),
            )
        except Exception as exc:
            violations: list[ContractViolation] = []
            failure_cases = getattr(exc, "failure_cases", None)
            if failure_cases is not None and hasattr(failure_cases, "to_dicts"):
                for row in failure_cases.to_dicts():
                    violations.append(
                        ContractViolation(
                            field_name=str(row.get("column") or "<schema>"),
                            rule=str(row.get("check") or "schema_error"),
                            message=str(row.get("failure_case") or exc),
                        )
                    )
            if not violations:
                violations.append(
                    ContractViolation(
                        field_name="<schema>",
                        rule="schema_error",
                        message=str(exc),
                    )
                )
            return ContractValidationResult(
                contract_name=contract.name,
                contract_version=contract.version,
                valid=False,
                row_count=df.height,
                violations=tuple(violations),
            )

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
            ContractValidationResult reporting validity and violations.
        """
        import polars as pl

        df = pl.from_arrow(table)
        if isinstance(df, pl.Series):
            df = df.to_frame()
        return self.validate_polars(df, contract)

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
        import pyarrow as pa

        total_rows = 0
        all_violations: list[ContractViolation] = []
        for idx, batch in enumerate(batches):
            table = pa.Table.from_batches([batch])
            result = self.validate_arrow(table, contract)
            total_rows += result.row_count
            for v in result.violations:
                all_violations.append(
                    ContractViolation(
                        field_name=v.field_name,
                        rule=v.rule,
                        message=f"[batch {idx}] {v.message}",
                        count=v.count,
                    )
                )

        return ContractValidationResult(
            contract_name=contract.name,
            contract_version=contract.version,
            valid=len(all_violations) == 0,
            row_count=total_rows,
            violations=tuple(all_violations),
        )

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
        fields = tuple(
            FieldContract(
                name=field.name,
                dtype=_arrow_type_to_token(field.type),
                nullable=field.nullable,
            )
            for field in schema
        )
        return DataContract(name=name, version=version, fields=fields, strict=strict)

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
        fields = tuple(
            FieldContract(
                name=col_name,
                dtype=_polars_dtype_to_token(dtype),
                nullable=True,
            )
            for col_name, dtype in schema.items()
        )
        return DataContract(name=name, version=version, fields=fields, strict=strict)


def _column_value_strategy(field_contract: FieldContract) -> st.SearchStrategy[Any]:
    """Create a Hypothesis value strategy for a single FieldContract."""
    from hypothesis import strategies as st

    dtype_name = field_contract.canonical_dtype
    if dtype_name.startswith("int"):
        min_v = (
            int(field_contract.min_value)
            if field_contract.min_value is not None
            else -1000
        )
        max_v = (
            int(field_contract.max_value)
            if field_contract.max_value is not None
            else 1000
        )
        base: st.SearchStrategy[Any] = st.integers(min_value=min_v, max_value=max_v)
    elif dtype_name.startswith("uint"):
        min_v = max(
            0,
            int(field_contract.min_value)
            if field_contract.min_value is not None
            else 0,
        )
        max_v = (
            int(field_contract.max_value)
            if field_contract.max_value is not None
            else 1000
        )
        base = st.integers(min_value=min_v, max_value=max_v)
    elif dtype_name.startswith("float"):
        min_f = (
            float(field_contract.min_value)
            if field_contract.min_value is not None
            else -1e4
        )
        max_f = (
            float(field_contract.max_value)
            if field_contract.max_value is not None
            else 1e4
        )
        base = st.floats(
            min_value=min_f,
            max_value=max_f,
            allow_nan=False,
            allow_infinity=False,
        )
    elif dtype_name == "boolean":
        base = st.booleans()
    elif dtype_name == "binary":
        base = st.binary(max_size=16)
    else:
        base = st.text(min_size=0, max_size=24)

    if field_contract.nullable:
        return st.one_of(st.none(), base)
    return base


def synthesize_polars_strategy(
    contract: DataContract,
    *,
    min_rows: int = 0,
    max_rows: int = 20,
) -> st.SearchStrategy[pl.DataFrame]:
    """Build a Hypothesis strategy yielding Polars DataFrames conforming to ``contract``.

    Args:
        contract: Declarative DataContract defining columns and constraints.
        min_rows: Minimum number of generated rows.
        max_rows: Maximum number of generated rows.

    Returns:
        Hypothesis SearchStrategy producing valid Polars DataFrames.

    Notes/Architectural Intent:
        Feeds directly into Hypothesis property tests and dual-oracle state
        machines without hand-coding boilerplate DataFrame generators per test.
    """
    import polars as pl
    from hypothesis import strategies as st

    @st.composite
    def _build_df(draw: st.DrawFn) -> pl.DataFrame:
        size = draw(st.integers(min_value=min_rows, max_value=max_rows))
        columns: dict[str, pl.Series] = {}
        for field_contract in contract.fields:
            dtype = _token_to_polars_dtype(field_contract.canonical_dtype)
            val_strat = _column_value_strategy(field_contract)
            if field_contract.unique and size > 0:
                values = draw(
                    st.lists(
                        val_strat,
                        min_size=size,
                        max_size=size,
                        unique=True,
                    )
                )
            else:
                values = draw(st.lists(val_strat, min_size=size, max_size=size))
            columns[field_contract.name] = pl.Series(
                name=field_contract.name,
                values=values,
                dtype=dtype,
            )
        return pl.DataFrame(columns)

    return _build_df()


__all__ = [
    "ColumnarContractValidator",
    "synthesize_polars_strategy",
]
