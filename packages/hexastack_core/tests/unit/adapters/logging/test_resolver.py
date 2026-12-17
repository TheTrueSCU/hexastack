"""Unit tests for get_logger LoggingPort resolution helper."""

from __future__ import annotations

from typing import Any

from hexastack_core.adapters.logging import (
    InMemoryLogger,
    StandardLogger,
    get_logger,
)
from hexastack_core.infra.container import MicroContainer
from hexastack_core.ports.logging import LoggingPort


def test_get_logger_prefers_explicit_logger() -> None:
    """Verify get_logger returns explicit LoggingPort when provided."""
    mem = InMemoryLogger()
    resolved = get_logger("test.mod", logger=mem)
    assert resolved is mem


def test_get_logger_resolves_from_container() -> None:
    """Verify get_logger resolves LoggingPort from a DI container."""
    container = MicroContainer()
    mem = InMemoryLogger()
    container.add_instance(mem, declared_class=LoggingPort)

    resolved = get_logger("test.mod", container=container)
    assert resolved is mem


def test_get_logger_falls_back_to_standard_logger() -> None:
    """Verify get_logger falls back to StandardLogger when no DI binding exists."""
    container = MicroContainer()
    resolved = get_logger("test.mod", container=container)
    assert isinstance(resolved, StandardLogger)


def test_get_logger_ignores_broken_container(broken_container: Any) -> None:
    """Verify get_logger safely falls back if container lookup raises."""
    resolved = get_logger("test.mod", container=broken_container)
    assert isinstance(resolved, StandardLogger)
