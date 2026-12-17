"""Mermaid resource interconnect topology builder for NiceGUI DevTools.

Notes/Architectural Intent:
    Introspects DI container bindings and CQRS registries to synthesize a
    Mermaid graph representing runtime interconnects and external ports.
"""

from __future__ import annotations

from hexastack_core.ports.container import ContainerPort
from hexastack_cqrs.ports.pipeline import ExecutionPipelinePort
from hexastack_ui.adapters.nicegui.devtools.cqrs import _extract_registered_cqrs

__all__ = ["generate_topology_mermaid"]


def _build_mermaid_middlewares(container: ContainerPort, lines: list[str]) -> None:
    """Append middleware chain nodes and links to Mermaid lines."""
    from hexastack_cqrs.ports.buses import CommandBusPort

    cmd_bus = container.resolve(CommandBusPort) if CommandBusPort in container else None
    middlewares = getattr(cmd_bus, "_middleware", []) if cmd_bus else []
    if not middlewares:
        lines.append('    Client --> Pipeline["Execution Pipeline"]')
        return

    mw_nodes: list[str] = []
    for idx, mw in enumerate(middlewares, 1):
        mw_name = type(mw).__name__
        mw_id = f"MW{idx}"
        lines.append(f'    {mw_id}["{idx}. {mw_name}"]')
        mw_nodes.append(mw_id)

    lines.append(f"    Client --> {mw_nodes[0]}")
    for i in range(len(mw_nodes) - 1):
        lines.append(f"    {mw_nodes[i]} --> {mw_nodes[i + 1]}")
    lines.append(f'    {mw_nodes[-1]} --> Pipeline["Execution Pipeline"]')


def _build_mermaid_cqrs(
    container: ContainerPort, lines: list[str]
) -> tuple[bool, list[str], list[str]]:
    """Append CQRS message nodes and links to Mermaid lines.

    Args:
        container: Dependency injection container.
        lines: Output list of Mermaid lines.

    Returns:
        Tuple of (has_cqrs, cmd_names, qry_names).

    Raises:
        None.

    Notes/Architectural Intent:
        Renders Mermaid CQRS subgraphs for commands and queries discovered via pipeline or container.
    """
    cmds, qrys = _extract_registered_cqrs(container)
    cmd_names = [getattr(k, "__name__", str(k)) for k in cmds.values()]
    qry_names = [getattr(k, "__name__", str(k)) for k in qrys.values()]

    has_cqrs = False
    if cmd_names:
        has_cqrs = True
        cmd_label = (
            f"Commands ({', '.join(cmd_names)})"
            if len(cmd_names) <= 3
            else f"Commands ({len(cmd_names)} registered)"
        )
        lines.append(f'    Pipeline --> Commands["{cmd_label}"]')

    if qry_names:
        has_cqrs = True
        qry_label = (
            f"Queries ({', '.join(qry_names)})"
            if len(qry_names) <= 3
            else f"Queries ({len(qry_names)} registered)"
        )
        lines.append(f'    Pipeline --> Queries["{qry_label}"]')

    return has_cqrs, cmd_names, qry_names


def _detect_sentry_presence(container: ContainerPort, service_names: list[str]) -> bool:
    """Check if Sentry adapter or logging integration is present in container."""
    if any("Sentry" in s for s in service_names):
        return True
    from hexastack_core.ports.logging import LoggingPort

    if LoggingPort in container:
        try:
            resolved_logger = container.resolve(LoggingPort)
            name = type(resolved_logger).__name__
            return "Sentry" in name or bool(
                getattr(resolved_logger, "is_connected", False)
            )
        except Exception:
            return False
    return False


def _append_storage_mermaid(
    lines: list[str], cmd_names: list[str], qry_names: list[str]
) -> None:
    """Append persistence links connecting commands or queries to Storage."""
    lines.append('    Storage["Persistence / Repositories"]')
    if cmd_names:
        lines.append("    Commands --> Storage")
    if qry_names:
        lines.append("    Queries --> Storage")
    if not cmd_names and not qry_names:
        lines.append("    Pipeline --> Storage")


def _build_mermaid_ports(
    container: ContainerPort,
    lines: list[str],
    cmd_names: list[str],
    qry_names: list[str],
) -> bool:
    """Append external port nodes and linkages to Mermaid lines.

    Returns:
        True if any external ports were added, False otherwise.
    """
    service_map = getattr(container, "_map", {})
    service_names = [getattr(cls, "__name__", str(cls)) for cls in service_map]

    has_event_bus = any("EventBus" in s for s in service_names)
    has_flags = any("FeatureFlag" in s or "Flag" in s for s in service_names)
    has_storage = any(
        "Repository" in s or "UnitOfWork" in s or "Database" in s for s in service_names
    )
    has_cache = any("Cache" in s or "Lock" in s for s in service_names)
    has_sentry = _detect_sentry_presence(container, service_names)

    if has_flags:
        lines.append('    Pipeline -.-> Flags["Feature Flag Port"]')

    if has_event_bus:
        lines.append('    EventBus["Distributed Event Bus"]')
        target = "Commands" if cmd_names else "Pipeline"
        lines.append(f"    {target} -.-> EventBus")

    if has_storage:
        _append_storage_mermaid(lines, cmd_names, qry_names)

    if has_cache:
        lines.append('    Pipeline -.-> Cache["Cache & Lock Ports"]')

    if has_sentry:
        lines.append('    Pipeline -.-> Sentry["Sentry Error Reporting"]')

    return bool(has_event_bus or has_flags or has_storage or has_cache or has_sentry)


def generate_topology_mermaid(
    container: ContainerPort,
    pipeline: ExecutionPipelinePort | None = None,
) -> str:
    """Generate a Mermaid diagram representing runtime resource interconnects.

    Inspects registered CQRS messages, middleware chains, event buses,
    repositories, and feature flag adapters in the DI container.

    Args:
        container: Application dependency injection container.
        pipeline: Optional CQRS execution pipeline port instance.

    Returns:
        Mermaid syntax string (graph LR).

    Raises:
        None.

    Notes/Architectural Intent:
        Constructs an architectural topology graph for real-time visualization
        in Hexastack DevTools, exposing data flow relationships between
        entrypoint clients, middlewares, command/query dispatchers, and external ports.
    """
    lines = ["graph LR", '    Client["Client / Entrypoint"]']
    _build_mermaid_middlewares(container, lines)
    has_cqrs, cmd_names, qry_names = _build_mermaid_cqrs(container, lines)
    has_ports = _build_mermaid_ports(container, lines, cmd_names, qry_names)

    if not has_cqrs and not has_ports:
        lines.append(
            '    Pipeline --> EmptyServices["DI Container (No services registered)"]'
        )

    return "\n".join(lines)


def _render_topology_tab(
    container: ContainerPort, pipeline: ExecutionPipelinePort | None = None
) -> None:
    """Render resource interconnect topology graph tab using Mermaid."""
    from nicegui import ui

    ui.label("Resource Interconnect Topology").classes("hx-section-heading")
    ui.label(
        "Interactive architectural interconnect graph across entrypoints, "
        "CQRS pipelines, event buses, and storage ports."
    ).classes("hx-subtext")

    mermaid_code = generate_topology_mermaid(container, pipeline)
    with ui.card().classes("hx-card w-full items-center justify-center p-4"):
        ui.mermaid(mermaid_code).classes("w-full")
