"""Logger resolution helper for LoggingPort with DI container and StandardLogger fallback.

Notes/Architectural Intent:
    Centralizes logger resolution so adapters and infra components can accept an
    optional ``LoggingPort`` or DI container while defaulting cleanly to
    ``StandardLogger(name)`` without scattering ``logging.getLogger`` calls.
"""

from __future__ import annotations

import contextlib
from typing import Any

from hexastack_core.adapters.logging.standard import StandardLogger
from hexastack_core.ports.logging import LoggingPort


def get_logger(
    name: str = "hexastack",
    *,
    logger: LoggingPort | None = None,
    container: Any | None = None,
) -> LoggingPort:
    """Resolve a ``LoggingPort`` from an explicit instance, DI container, or fallback.

    Args:
        name: Standard logger name used when falling back to ``StandardLogger``.
        logger: Optional pre-resolved ``LoggingPort`` instance.
        container: Optional DI container supporting ``LoggingPort in container``
            and ``container.resolve(LoggingPort)``.

    Returns:
        A ``LoggingPort`` implementation.

    Raises:
        None.
    """
    if logger is not None:
        return logger
    if container is not None:
        with contextlib.suppress(Exception):
            if LoggingPort in container:
                resolved = container.resolve(LoggingPort)
                if isinstance(resolved, LoggingPort):
                    return resolved
    return StandardLogger(name)


__all__ = ["get_logger"]
