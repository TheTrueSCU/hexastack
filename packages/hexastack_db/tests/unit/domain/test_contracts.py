"""Unit tests for hexastack_db.domain.contracts."""

from __future__ import annotations

import pytest

from hexastack_db.domain.contracts import (
    CompatibilityMode,
    DataContract,
    FieldContract,
    SchemaChangeKind,
    check_contract_compatibility,
)


def _sample_contract(version: str = "1.0.0") -> DataContract:
    return DataContract(
        name="orders",
        version=version,
        fields=(
            FieldContract(name="id", dtype="int64", nullable=False, unique=True),
            FieldContract(
                name="amount", dtype="float64", nullable=False, min_value=0.0
            ),
            FieldContract(name="note", dtype="utf8", nullable=True),
        ),
    )


def test_field_contract_validation_errors() -> None:
    """FieldContract rejects empty names, empty dtypes, and inverted bounds."""
    with pytest.raises(ValueError, match="name"):
        FieldContract(name="  ", dtype="int64")
    with pytest.raises(ValueError, match="dtype"):
        FieldContract(name="id", dtype="")
    with pytest.raises(ValueError, match="min_value"):
        FieldContract(name="x", dtype="int64", min_value=10, max_value=5)


def test_data_contract_validation_errors() -> None:
    """DataContract rejects empty name/version and duplicate field names."""
    with pytest.raises(ValueError, match="name"):
        DataContract(name="", version="1.0.0", fields=())
    with pytest.raises(ValueError, match="version"):
        DataContract(name="orders", version="", fields=())
    with pytest.raises(ValueError, match="Duplicate"):
        DataContract(
            name="orders",
            version="1.0.0",
            fields=(
                FieldContract(name="id", dtype="int64"),
                FieldContract(name="id", dtype="utf8"),
            ),
        )


def test_canonical_dtype_aliases() -> None:
    """Arrow/Polars dtype aliases normalize to identical canonical tokens."""
    assert FieldContract(name="a", dtype="large_string").canonical_dtype == "utf8"
    assert FieldContract(name="b", dtype="str").canonical_dtype == "utf8"
    assert FieldContract(name="c", dtype="double").canonical_dtype == "float64"
    assert FieldContract(name="d", dtype="bool").canonical_dtype == "boolean"


def test_strict_compatibility_rejects_any_difference() -> None:
    """Strict mode flags added, removed, and modified fields as breaking."""
    producer = _sample_contract("1.0.0")
    same_diff = check_contract_compatibility(
        producer, producer, CompatibilityMode.STRICT
    )
    assert same_diff.compatible is True
    assert same_diff.changes == ()

    consumer_with_extra = DataContract(
        name="orders",
        version="1.1.0",
        fields=(
            *producer.fields,
            FieldContract(name="region", dtype="utf8", nullable=True),
        ),
    )
    diff = check_contract_compatibility(
        producer, consumer_with_extra, CompatibilityMode.STRICT
    )
    assert diff.compatible is False
    assert len(diff.breaking_changes) == 1
    assert diff.breaking_changes[0].kind is SchemaChangeKind.FIELD_REMOVED


def test_backward_compatibility_allows_nullable_additions_and_widening() -> None:
    """Backward mode permits extra nullable producer fields and numeric widening."""
    producer = DataContract(
        name="metrics",
        version="2.0.0",
        fields=(
            FieldContract(name="count", dtype="int32", nullable=False, min_value=0),
            FieldContract(name="extra", dtype="utf8", nullable=True),
        ),
    )
    consumer = DataContract(
        name="metrics",
        version="1.0.0",
        fields=(
            FieldContract(name="count", dtype="int64", nullable=True, min_value=0),
        ),
    )
    diff = check_contract_compatibility(producer, consumer, CompatibilityMode.BACKWARD)
    assert diff.compatible is True
    assert any(c.kind is SchemaChangeKind.FIELD_ADDED for c in diff.changes)
    assert any(c.kind is SchemaChangeKind.TYPE_CHANGED for c in diff.changes)


def test_backward_compatibility_rejects_non_nullable_addition_and_narrowing() -> None:
    """Backward mode flags new non-nullable producer fields and narrowing casts."""
    producer = DataContract(
        name="metrics",
        version="2.0.0",
        fields=(
            FieldContract(name="count", dtype="int64", nullable=True),
            FieldContract(name="required_tag", dtype="utf8", nullable=False),
        ),
    )
    consumer = DataContract(
        name="metrics",
        version="1.0.0",
        fields=(FieldContract(name="count", dtype="int32", nullable=False),),
    )
    diff = check_contract_compatibility(producer, consumer, CompatibilityMode.BACKWARD)
    assert diff.compatible is False
    kinds = {c.kind for c in diff.breaking_changes}
    assert SchemaChangeKind.FIELD_ADDED in kinds
    assert SchemaChangeKind.TYPE_CHANGED in kinds
    assert SchemaChangeKind.NULLABILITY_CHANGED in kinds


def test_forward_compatibility_allows_missing_nullable_consumer_field() -> None:
    """Forward mode allows producers to omit fields that consumers treat as nullable."""
    producer = DataContract(
        name="events",
        version="1.0.0",
        fields=(FieldContract(name="id", dtype="int64", nullable=False),),
    )
    consumer = DataContract(
        name="events",
        version="2.0.0",
        fields=(
            FieldContract(name="id", dtype="int64", nullable=False),
            FieldContract(name="trace_id", dtype="utf8", nullable=True),
        ),
    )
    diff = check_contract_compatibility(producer, consumer, CompatibilityMode.FORWARD)
    assert diff.compatible is True
