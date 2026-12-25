"""Unit tests for hexastack_db.adapters.contracts."""

from __future__ import annotations

import polars as pl
import pyarrow as pa

from hexastack_db.adapters.contracts import (
    ColumnarContractValidator,
    synthesize_polars_strategy,
)
from hexastack_db.domain.contracts import DataContract, FieldContract


def _contract() -> DataContract:
    return DataContract(
        name="jobs",
        version="1.0.0",
        fields=(
            FieldContract(name="id", dtype="int64", nullable=False, unique=True),
            FieldContract(
                name="score",
                dtype="float64",
                nullable=False,
                min_value=0.0,
                max_value=1.0,
            ),
            FieldContract(name="label", dtype="utf8", nullable=True),
        ),
        strict=True,
    )


def test_validate_polars_valid_dataset() -> None:
    """Valid Polars DataFrame passes contract validation."""
    validator = ColumnarContractValidator(prefer_pandera=False)
    df = pl.DataFrame(
        {
            "id": [1, 2, 3],
            "score": [0.1, 0.5, 1.0],
            "label": ["a", None, "c"],
        }
    )
    result = validator.validate_polars(df, _contract())
    assert result.valid is True
    assert result.row_count == 3
    assert result.violations == ()


def test_validate_polars_detects_violations() -> None:
    """Validator catches nullability, uniqueness, bounds, and extra column errors."""
    validator = ColumnarContractValidator(prefer_pandera=False)
    df = pl.DataFrame(
        {
            "id": [1, 1, None],
            "score": [-0.5, 1.5, 0.2],
            "label": ["a", "b", "c"],
            "extra": [1, 2, 3],
        }
    )
    result = validator.validate_polars(df, _contract())
    assert result.valid is False
    rules = {v.rule for v in result.violations}
    assert "unexpected_column" in rules
    assert "nullable" in rules
    assert "unique" in rules
    assert "min_value" in rules
    assert "max_value" in rules


def test_validate_polars_missing_and_dtype_mismatch() -> None:
    """Validator catches missing columns and dtype mismatches."""
    validator = ColumnarContractValidator(prefer_pandera=False)
    df = pl.DataFrame({"id": ["not-an-int"]})
    result = validator.validate_polars(df, _contract())
    assert result.valid is False
    rules = {v.rule for v in result.violations}
    assert "dtype" in rules
    assert "missing_column" in rules


def test_validate_arrow_and_record_batches() -> None:
    """Arrow Table and RecordBatch stream validation report aggregated counts."""
    validator = ColumnarContractValidator(prefer_pandera=False)
    table = pa.table(
        {
            "id": pa.array([1, 2], type=pa.int64()),
            "score": pa.array([0.2, 0.8], type=pa.float64()),
            "label": pa.array(["x", None], type=pa.string()),
        }
    )
    table_result = validator.validate_arrow(table, _contract())
    assert table_result.valid is True
    assert table_result.row_count == 2

    batches = table.to_batches(max_chunksize=1)
    batch_result = validator.validate_record_batches(batches, _contract())
    assert batch_result.valid is True
    assert batch_result.row_count == 2


def test_infer_contracts_from_arrow_and_polars_schemas() -> None:
    """Schema inference yields matching FieldContract definitions."""
    validator = ColumnarContractValidator(prefer_pandera=False)
    arrow_schema = pa.schema(
        [
            pa.field("id", pa.int64(), nullable=False),
            pa.field("name", pa.string(), nullable=True),
        ]
    )
    c_arrow = validator.from_arrow_schema(arrow_schema, name="users")
    assert c_arrow.name == "users"
    assert [f.canonical_dtype for f in c_arrow.fields] == ["int64", "utf8"]
    assert [f.nullable for f in c_arrow.fields] == [False, True]

    pl_schema = pl.Schema({"id": pl.Int64, "name": pl.String})
    c_pl = validator.from_polars_schema(pl_schema, name="users")
    assert [f.canonical_dtype for f in c_pl.fields] == ["int64", "utf8"]


def test_synthesize_polars_strategy_produces_valid_frames() -> None:
    """Generated Hypothesis strategy produces DataFrames conforming to contract."""
    from hypothesis import given, settings

    contract = _contract()
    validator = ColumnarContractValidator(prefer_pandera=False)

    @given(df=synthesize_polars_strategy(contract, min_rows=0, max_rows=10))
    @settings(max_examples=15, deadline=None)
    def _check(df: pl.DataFrame) -> None:
        result = validator.validate_polars(df, contract)
        assert result.valid is True, f"Violations: {result.violations}"

    _check()
