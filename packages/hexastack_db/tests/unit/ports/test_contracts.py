"""Unit tests for hexastack_db.ports.contracts."""

from __future__ import annotations

import inspect
from typing import Any

import pytest

from hexastack_db.ports.contracts import DataContractValidatorPort


def test_port_is_abstract() -> None:
    """DataContractValidatorPort cannot be instantiated directly."""
    assert inspect.isabstract(DataContractValidatorPort)
    port_cls: Any = DataContractValidatorPort
    with pytest.raises(TypeError):
        port_cls()
