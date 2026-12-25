"""Hypothesis property tests for hexastack_db columnar data contracts."""

from __future__ import annotations

import string

from hypothesis import given, settings
from hypothesis import strategies as st

from hexastack_db.domain.contracts import (
    CompatibilityMode,
    DataContract,
    FieldContract,
    check_contract_compatibility,
)

_DTYPE_TOKENS = st.sampled_from(
    ["int8", "int16", "int32", "int64", "float32", "float64", "utf8", "boolean"]
)
_FIELD_NAMES = st.text(
    alphabet=string.ascii_lowercase + "_",
    min_size=1,
    max_size=12,
)


@st.composite
def _contract_strategy(draw: st.DrawFn) -> DataContract:
    names = draw(st.lists(_FIELD_NAMES, min_size=1, max_size=5, unique=True))
    fields = tuple(
        FieldContract(
            name=name,
            dtype=draw(_DTYPE_TOKENS),
            nullable=draw(st.booleans()),
        )
        for name in names
    )
    return DataContract(name="prop_contract", version="1.0.0", fields=fields)


@given(
    contract=_contract_strategy(),
    mode=st.sampled_from(list(CompatibilityMode)),
)
@settings(max_examples=40, deadline=None)
def test_compatibility_is_reflexive(
    contract: DataContract, mode: CompatibilityMode
) -> None:
    """Every DataContract is compatible with itself under all compatibility modes."""
    diff = check_contract_compatibility(contract, contract, mode)
    assert diff.compatible is True
    assert diff.changes == ()


@given(contract=_contract_strategy())
@settings(max_examples=40, deadline=None)
def test_strict_compatibility_rejects_extra_field(contract: DataContract) -> None:
    """Adding an unexpected field breaks strict compatibility."""
    extra_name = "extra_col_zzz"
    extended = DataContract(
        name=contract.name,
        version="2.0.0",
        fields=(
            *contract.fields,
            FieldContract(name=extra_name, dtype="utf8", nullable=True),
        ),
    )
    strict_diff = check_contract_compatibility(
        extended, contract, CompatibilityMode.STRICT
    )
    assert strict_diff.compatible is False

    backward_diff = check_contract_compatibility(
        extended, contract, CompatibilityMode.BACKWARD
    )
    assert backward_diff.compatible is True
