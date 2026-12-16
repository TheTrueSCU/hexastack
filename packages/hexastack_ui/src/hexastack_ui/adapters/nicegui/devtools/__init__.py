"""Turnkey DevTools diagnostic dashboard built on NiceGUI.

Notes/Architectural Intent:
    Renders an interactive inspector for CQRS registries, command bus middlewares,
    feature flag state, DI container bindings, workflow DAGs, and resource topology.
"""

from __future__ import annotations

from hexastack_ui.adapters.nicegui.devtools.dashboard import mount_devtools_dashboard
from hexastack_ui.adapters.nicegui.devtools.topology import generate_topology_mermaid

__all__ = [
    "generate_topology_mermaid",
    "mount_devtools_dashboard",
]
