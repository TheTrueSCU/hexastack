"""Core hexagonal architecture primitives, ports, and utilities.

Notes/Architectural Intent:
    ``testing`` is lazily re-exported via PEP 562 so importing
    ``hexastack_core`` in production environments without ``pytest``
    installed never fails on ``hexastack_core.testing.flags``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from hexastack_core import adapters, domain, exceptions, infra, ports, utils
from hexastack_core.utils.concurrency import auto_async, to_async
from hexastack_core.utils.lazy_exports import get_lazy_dir, resolve_lazy_export

if TYPE_CHECKING:
    from hexastack_core import testing

_LAZY_EXPORTS: dict[str, tuple[str, str | None]] = {
    "testing": ("hexastack_core.testing", None),
}


def __getattr__(name: str) -> Any:
    """Lazily resolve optional/test-only subpackages on first access.

    Args:
        name: Attribute name requested on ``hexastack_core``.

    Returns:
        The resolved subpackage module.

    Raises:
        AttributeError: If ``name`` is not a declared lazy export.

    Notes/Architectural Intent:
        Defers importing ``hexastack_core.testing`` until explicitly accessed
        so production runtimes without ``pytest`` can import ``hexastack_core``.
    """
    return resolve_lazy_export(name, _LAZY_EXPORTS, __name__, globals())


def __dir__() -> list[str]:
    """Return sorted module attributes including lazy exports.

    Returns:
        Sorted list of module attribute names.

    Notes/Architectural Intent:
        Preserves discoverability of ``testing`` in ``dir(hexastack_core)``
        without eagerly importing it.
    """
    return get_lazy_dir(_LAZY_EXPORTS, globals())


__all__ = [
    "adapters",
    "auto_async",
    "domain",
    "exceptions",
    "infra",
    "ports",
    "testing",
    "to_async",
    "utils",
]
