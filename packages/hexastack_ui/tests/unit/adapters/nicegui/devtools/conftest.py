"""Shared fake port/adapter stubs for devtools topology unit tests."""

from __future__ import annotations

from typing import Any

import pytest


class FakeEventBusPort:
    """Stub port representing a distributed event bus."""


class FakeFeatureFlagPort:
    """Stub port representing a feature-flag provider."""


class FakeOrderRepository:
    """Stub port representing a repository."""


class FakeCachePort:
    """Stub port representing a cache/lock provider."""


class FakeEventBusAdapter:
    """Stub adapter representing an event bus implementation."""


class FakeDatabaseUnitOfWork:
    """Stub adapter representing a database unit of work."""


@pytest.fixture
def fake_topology_ports() -> dict[str, type[Any]]:
    """Return stub port/adapter classes keyed by role."""
    return {
        "event_bus_port": FakeEventBusPort,
        "feature_flag_port": FakeFeatureFlagPort,
        "order_repo": FakeOrderRepository,
        "cache_port": FakeCachePort,
        "event_bus_adapter": FakeEventBusAdapter,
        "db_uow": FakeDatabaseUnitOfWork,
    }
