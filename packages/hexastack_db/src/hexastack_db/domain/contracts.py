"""Pure domain models for declarative columnar data contracts and evolution checks.

Notes/Architectural Intent:
    Encapsulates engine-agnostic schema contracts, validation outcomes, and
    compatibility diffing for Arrow, Parquet, and Polars datasets. Keeping
    these models pure in ``domain/`` preserves hexagonal boundaries and enables
    deterministic compatibility verification without optional I/O libraries.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class CompatibilityMode(StrEnum):
    """Schema evolution compatibility policy between producer and consumer."""

    STRICT = "strict"
    FORWARD = "forward"
    BACKWARD = "backward"


class SchemaChangeKind(StrEnum):
    """Classification of a schema change detected during contract diffing."""

    FIELD_ADDED = "field_added"
    FIELD_REMOVED = "field_removed"
    TYPE_CHANGED = "type_changed"
    NULLABILITY_CHANGED = "nullability_changed"
    BOUNDS_CHANGED = "bounds_changed"


_NUMERIC_WIDENING_RANK: dict[str, int] = {
    "int8": 1,
    "int16": 2,
    "int32": 3,
    "int64": 4,
    "uint8": 1,
    "uint16": 2,
    "uint32": 3,
    "uint64": 4,
    "float32": 5,
    "float64": 6,
}

_INT_TO_FLOAT_COMPAT: frozenset[tuple[str, str]] = frozenset(
    {
        ("int8", "float32"),
        ("int8", "float64"),
        ("int16", "float32"),
        ("int16", "float64"),
        ("int32", "float64"),
        ("uint8", "float32"),
        ("uint8", "float64"),
        ("uint16", "float32"),
        ("uint16", "float64"),
        ("uint32", "float64"),
    }
)


def _normalize_dtype(dtype: str) -> str:
    """Normalize Arrow/Polars dtype aliases to a canonical lowercase token."""
    raw = dtype.strip().lower()
    aliases = {
        "int64": "int64",
        "int32": "int32",
        "int16": "int16",
        "int8": "int8",
        "uint64": "uint64",
        "uint32": "uint32",
        "uint16": "uint16",
        "uint8": "uint8",
        "float64": "float64",
        "double": "float64",
        "float32": "float32",
        "float": "float32",
        "string": "utf8",
        "large_string": "utf8",
        "large_utf8": "utf8",
        "utf8": "utf8",
        "str": "utf8",
        "bool": "boolean",
        "boolean": "boolean",
        "binary": "binary",
        "large_binary": "binary",
        "date32[day]": "date",
        "date": "date",
    }
    return aliases.get(raw, raw)


def _is_widening_type_change(source_dtype: str, target_dtype: str) -> bool:
    """Return True when ``source_dtype`` safely widens into ``target_dtype``."""
    src = _normalize_dtype(source_dtype)
    tgt = _normalize_dtype(target_dtype)
    if src == tgt:
        return True
    if (src, tgt) in _INT_TO_FLOAT_COMPAT:
        return True
    src_family = src.rstrip("0123456789")
    tgt_family = tgt.rstrip("0123456789")
    if (
        src_family == tgt_family
        and src in _NUMERIC_WIDENING_RANK
        and tgt in _NUMERIC_WIDENING_RANK
    ):
        return _NUMERIC_WIDENING_RANK[src] < _NUMERIC_WIDENING_RANK[tgt]
    return False


@dataclass(frozen=True)
class FieldContract:
    """Declarative contract for a single columnar field.

    Notes/Architectural Intent:
        Uses canonical string type tokens so contracts remain serializable and
        decoupled from Arrow or Polars runtime classes.
    """

    name: str
    dtype: str
    nullable: bool = True
    min_value: float | int | None = None
    max_value: float | int | None = None
    unique: bool = False

    def __post_init__(self) -> None:
        """Validate field contract invariants.

        Raises:
            ValueError: If name/dtype is empty or min_value exceeds max_value.
        """
        if not self.name.strip():
            raise ValueError("FieldContract.name must not be empty.")
        if not self.dtype.strip():
            raise ValueError("FieldContract.dtype must not be empty.")
        if (
            self.min_value is not None
            and self.max_value is not None
            and self.min_value > self.max_value
        ):
            raise ValueError(
                f"Field '{self.name}' min_value ({self.min_value}) exceeds max_value ({self.max_value})."
            )

    @property
    def canonical_dtype(self) -> str:
        """Normalized canonical dtype identifier."""
        return _normalize_dtype(self.dtype)


@dataclass(frozen=True)
class DataContract:
    """Declarative contract describing a columnar dataset schema.

    Notes/Architectural Intent:
        Represents the producer/consumer agreement for Arrow RecordBatches,
        Parquet exports, and Polars DataFrames crossing service boundaries.
    """

    name: str
    version: str
    fields: tuple[FieldContract, ...]
    description: str = ""
    strict: bool = True

    def __post_init__(self) -> None:
        """Validate uniqueness of declared field names.

        Raises:
            ValueError: If name/version is empty or field names contain duplicates.
        """
        if not self.name.strip():
            raise ValueError("DataContract.name must not be empty.")
        if not self.version.strip():
            raise ValueError("DataContract.version must not be empty.")
        seen: set[str] = set()
        for f in self.fields:
            if f.name in seen:
                raise ValueError(
                    f"Duplicate field '{f.name}' in DataContract '{self.name}'."
                )
            seen.add(f.name)

    def field_map(self) -> dict[str, FieldContract]:
        """Return a mapping of field name to FieldContract."""
        return {f.name: f for f in self.fields}


@dataclass(frozen=True)
class SchemaChange:
    """Single detected schema difference between producer and consumer contracts."""

    field_name: str
    kind: SchemaChangeKind
    breaking: bool
    message: str


@dataclass(frozen=True)
class ContractDiff:
    """Result of comparing a producer contract against a consumer contract."""

    mode: CompatibilityMode
    changes: tuple[SchemaChange, ...] = field(default_factory=tuple)

    @property
    def compatible(self) -> bool:
        """Return True when no breaking schema changes were detected."""
        return not any(change.breaking for change in self.changes)

    @property
    def breaking_changes(self) -> tuple[SchemaChange, ...]:
        """Return only the breaking changes."""
        return tuple(change for change in self.changes if change.breaking)


@dataclass(frozen=True)
class ContractViolation:
    """Single data validation violation against a FieldContract or DataContract."""

    field_name: str
    rule: str
    message: str
    count: int = 1


@dataclass(frozen=True)
class ContractValidationResult:
    """Summary outcome of validating a dataset against a DataContract."""

    contract_name: str
    contract_version: str
    valid: bool
    row_count: int
    violations: tuple[ContractViolation, ...] = field(default_factory=tuple)


def _compare_field_pair(
    producer_field: FieldContract,
    consumer_field: FieldContract,
    mode: CompatibilityMode,
) -> list[SchemaChange]:
    """Compare matching field definitions under the requested compatibility mode."""
    changes: list[SchemaChange] = []
    name = consumer_field.name

    src_type = producer_field.canonical_dtype
    tgt_type = consumer_field.canonical_dtype
    if src_type != tgt_type:
        if mode is CompatibilityMode.STRICT:
            breaking = True
        elif mode is CompatibilityMode.BACKWARD:
            breaking = not _is_widening_type_change(src_type, tgt_type)
        else:
            breaking = not _is_widening_type_change(tgt_type, src_type)
        changes.append(
            SchemaChange(
                field_name=name,
                kind=SchemaChangeKind.TYPE_CHANGED,
                breaking=breaking,
                message=f"Field '{name}' dtype changed from '{src_type}' to '{tgt_type}'.",
            )
        )

    if producer_field.nullable != consumer_field.nullable:
        if mode is CompatibilityMode.STRICT:
            breaking = True
        elif mode is CompatibilityMode.BACKWARD:
            # Producer nullable -> consumer non-nullable breaks consumers on nulls.
            breaking = producer_field.nullable and not consumer_field.nullable
        else:
            # Forward: producer non-nullable -> consumer nullable is safe for older consumers.
            breaking = not producer_field.nullable and consumer_field.nullable
        changes.append(
            SchemaChange(
                field_name=name,
                kind=SchemaChangeKind.NULLABILITY_CHANGED,
                breaking=breaking,
                message=(
                    f"Field '{name}' nullability changed from "
                    f"{producer_field.nullable} to {consumer_field.nullable}."
                ),
            )
        )

    if (
        producer_field.min_value != consumer_field.min_value
        or producer_field.max_value != consumer_field.max_value
    ):
        tightened = (
            consumer_field.min_value is not None
            and (
                producer_field.min_value is None
                or producer_field.min_value < consumer_field.min_value
            )
        ) or (
            consumer_field.max_value is not None
            and (
                producer_field.max_value is None
                or producer_field.max_value > consumer_field.max_value
            )
        )
        breaking = True if mode is CompatibilityMode.STRICT else tightened
        changes.append(
            SchemaChange(
                field_name=name,
                kind=SchemaChangeKind.BOUNDS_CHANGED,
                breaking=breaking,
                message=(
                    f"Field '{name}' bounds changed from "
                    f"[{producer_field.min_value}, {producer_field.max_value}] to "
                    f"[{consumer_field.min_value}, {consumer_field.max_value}]."
                ),
            )
        )

    return changes


def check_contract_compatibility(
    producer: DataContract,
    consumer: DataContract,
    mode: CompatibilityMode = CompatibilityMode.STRICT,
) -> ContractDiff:
    """Evaluate schema compatibility between a producer and consumer contract.

    Args:
        producer: DataContract describing emitted payloads.
        consumer: DataContract describing expected payloads.
        mode: Compatibility policy (``STRICT``, ``FORWARD``, or ``BACKWARD``).

    Returns:
        ContractDiff listing all detected changes and whether the pair is compatible.

    Notes/Architectural Intent:
        Under ``BACKWARD``, consumers can safely ignore newly added nullable
        fields from producers and widen numeric types. Under ``FORWARD``,
        producers may omit fields that are nullable in the consumer schema.
    """
    producer_fields = producer.field_map()
    consumer_fields = consumer.field_map()
    changes: list[SchemaChange] = []

    for name, c_field in consumer_fields.items():
        if name not in producer_fields:
            if mode is CompatibilityMode.STRICT:
                breaking = True
            elif mode is CompatibilityMode.FORWARD:
                breaking = not c_field.nullable
            else:
                breaking = True
            changes.append(
                SchemaChange(
                    field_name=name,
                    kind=SchemaChangeKind.FIELD_REMOVED,
                    breaking=breaking,
                    message=f"Required consumer field '{name}' missing from producer schema.",
                )
            )
        else:
            changes.extend(_compare_field_pair(producer_fields[name], c_field, mode))

    for name, p_field in producer_fields.items():
        if name not in consumer_fields:
            if mode is CompatibilityMode.STRICT:
                breaking = True
            elif mode is CompatibilityMode.BACKWARD:
                breaking = not p_field.nullable
            else:
                breaking = False
            changes.append(
                SchemaChange(
                    field_name=name,
                    kind=SchemaChangeKind.FIELD_ADDED,
                    breaking=breaking,
                    message=f"Producer field '{name}' not declared in consumer schema.",
                )
            )

    return ContractDiff(mode=mode, changes=tuple(changes))


__all__ = [
    "check_contract_compatibility",
    "CompatibilityMode",
    "ContractDiff",
    "ContractValidationResult",
    "ContractViolation",
    "DataContract",
    "FieldContract",
    "SchemaChange",
    "SchemaChangeKind",
]
