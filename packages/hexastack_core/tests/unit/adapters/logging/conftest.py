"""Shared test fixtures for hexastack_core logging adapter tests."""

from __future__ import annotations

import pytest


class BrokenContainer:
    """Test double container whose membership check raises RuntimeError."""

    def __contains__(self, _item: object) -> bool:
        raise RuntimeError("boom")


@pytest.fixture
def broken_container() -> BrokenContainer:
    """Return a container whose ``in`` operator raises RuntimeError."""
    return BrokenContainer()
