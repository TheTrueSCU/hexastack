from abc import ABC, abstractmethod
from typing import TypeAlias

from hexastack_core.ports.composite import consolidate, ignore_results

Extras: TypeAlias = dict[str, object]


class LoggingPort(ABC):
    """Abstract port interface for structured logging operations.

    Notes/Architectural Intent:
        Abstracts system logging implementation details (e.g. structlog, standard logging)
        away from domain and application layers.
    """

    @abstractmethod
    @consolidate(ignore_results, fail_fast=False)
    def critical(
        self,
        message: str,
        extra: Extras | None = None,
        exc: Exception | None = None,
    ) -> None:
        """Log a critical-level message with optional exception context."""

    @abstractmethod
    @consolidate(ignore_results, fail_fast=False)
    def debug(self, message: str, extra: Extras | None = None) -> None:
        """Log a debug-level message."""

    @abstractmethod
    @consolidate(ignore_results, fail_fast=False)
    def error(
        self,
        message: str,
        extra: Extras | None = None,
        exc: Exception | None = None,
    ) -> None:
        """Log an error-level message with optional exception context."""

    @abstractmethod
    @consolidate(ignore_results, fail_fast=False)
    def info(self, message: str, extra: Extras | None = None) -> None:
        """Log an info-level message."""

    @abstractmethod
    @consolidate(ignore_results, fail_fast=False)
    def warning(self, message: str, extra: Extras | None = None) -> None:
        """Log a warning-level message."""


__all__ = [
    "Extras",
    "LoggingPort",
]
