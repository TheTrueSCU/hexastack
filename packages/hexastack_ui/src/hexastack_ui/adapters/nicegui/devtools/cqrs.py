"""CQRS registry inspection and live ping runner for NiceGUI DevTools.

Notes/Architectural Intent:
    Introspects ExecutionPipelinePort or container registries to render registered
    commands/queries, middleware chains, and an interactive ping command runner.
"""

from __future__ import annotations

from typing import Any

from hexastack_core.ports.container import ContainerPort
from hexastack_cqrs.ports.pipeline import ExecutionPipelinePort
from hexastack_ui.adapters.nicegui.tables import (
    build_mobile_card_slot,
    create_responsive_table,
)


def _resolve_pipeline_from_container(
    container: ContainerPort,
) -> ExecutionPipelinePort | None:
    """Resolve an ExecutionPipelinePort from a DI container, checking port and subclasses.

    Args:
        container: Dependency injection container to inspect.

    Returns:
        ExecutionPipelinePort instance if registered or resolvable, else None.

    Raises:
        None.

    Notes/Architectural Intent:
        Inspects declared port first, followed by introspecting registered types in
        the container to support concrete subclasses without hardcoded infra imports.
    """
    if ExecutionPipelinePort in container:
        return container.resolve(ExecutionPipelinePort)
    for cls in getattr(container, "_map", {}):
        if isinstance(cls, type) and issubclass(cls, ExecutionPipelinePort):
            return container.resolve(cls)
    return None


def _extract_cqrs_from_pipeline(
    pipeline: ExecutionPipelinePort,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Extract registered commands and queries from an ExecutionPipelinePort."""
    cmds: dict[str, Any] = {}
    qrys: dict[str, Any] = {}
    try:
        res_cmds = pipeline.get_registered_commands()
        if isinstance(res_cmds, dict):
            cmds = res_cmds
    except Exception:
        pass
    try:
        res_qrys = pipeline.get_registered_queries()
        if isinstance(res_qrys, dict):
            qrys = res_qrys
    except Exception:
        pass
    return cmds, qrys


def _extract_cqrs_from_container(
    container: ContainerPort,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Extract registered commands and queries by introspecting container registries."""
    cmds: dict[str, Any] = {}
    qrys: dict[str, Any] = {}
    for reg_cls in getattr(container, "_map", {}):
        cls_name = getattr(reg_cls, "__name__", "")
        if cls_name == "CommandRegistry" and reg_cls in container:
            try:
                creg = container.resolve(reg_cls)
                cmds = getattr(creg, "all", {})
            except Exception:
                pass
        elif cls_name == "QueryRegistry" and reg_cls in container:
            try:
                qreg = container.resolve(reg_cls)
                qrys = getattr(qreg, "all", {})
            except Exception:
                pass
    return cmds, qrys


def _extract_registered_cqrs(
    container: ContainerPort,
    pipeline: ExecutionPipelinePort | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Extract registered commands and queries from pipeline or container fallback.

    Args:
        container: Dependency injection container.
        pipeline: Optional ExecutionPipelinePort instance.

    Returns:
        Tuple of (commands_dict, queries_dict).

    Raises:
        None.

    Notes/Architectural Intent:
        Queries ExecutionPipelinePort first for registered message schemas. If absent,
        falls back to inspecting CommandRegistry and QueryRegistry in the container
        without directly importing concrete infra classes.
    """
    pipe = pipeline or _resolve_pipeline_from_container(container)
    if pipe is not None:
        cmds, qrys = _extract_cqrs_from_pipeline(pipe)
        if cmds or qrys:
            return cmds, qrys
    return _extract_cqrs_from_container(container)


def _find_ping_command(
    container: ContainerPort,
    pipeline: ExecutionPipelinePort | None,
) -> type[Any] | None:
    """Find a registered Command type with 'ping' in its name.

    Args:
        container: Dependency injection container.
        pipeline: ExecutionPipelinePort instance if available.

    Returns:
        Command class if found, otherwise None.

    Raises:
        None.

    Notes/Architectural Intent:
        Supports dynamic DevTools ping command discovery across varying application models.
    """
    cmds, _ = _extract_registered_cqrs(container, pipeline)
    for name, cls in cmds.items():
        if "ping" in str(name).lower():
            return cls
    return None


def _render_cqrs_messages(container: ContainerPort) -> None:
    """Render table of registered CQRS message contracts."""
    from nicegui import ui

    ui.label("Registered CQRS Commands & Queries").classes("hx-section-heading")

    cmds, qrys = _extract_registered_cqrs(container)
    commands_list = [
        {"type": "Command", "name": getattr(k, "__name__", str(k))}
        for k in cmds.values()
    ]
    queries_list = [
        {"type": "Query", "name": getattr(k, "__name__", str(k))} for k in qrys.values()
    ]

    cqrs_rows = commands_list + queries_list

    if cqrs_rows:
        create_responsive_table(
            columns=[
                {
                    "name": "type",
                    "label": "Message Type",
                    "field": "type",
                    "sortable": True,
                },
                {
                    "name": "name",
                    "label": "Class Name",
                    "field": "name",
                    "sortable": True,
                },
            ],
            rows=cqrs_rows,
            row_key="name",
            classes="w-full mb-6",
            mobile_card_slot=build_mobile_card_slot(
                title_expr="props.row.name",
                badge_html='<q-badge color="blue-9">{{ props.row.type }}</q-badge>',
                exclude_fields=("type",),
            ),
        )
    else:
        ui.label("No CQRS messages registered in container.").classes("hx-empty-label")


def _render_middleware_chain(middlewares: list[Any]) -> None:
    """Render visual chain of active command bus middlewares."""
    from nicegui import ui

    ui.label("Command Bus Middleware Pipeline").classes("hx-section-heading")
    if middlewares:
        with (
            ui.card().classes("hx-card"),
            ui.row().classes("items-center flex-wrap gap-2"),
        ):
            for idx, mw in enumerate(middlewares, 1):
                mw_name = type(mw).__name__
                ui.chip(
                    f"{idx}. {mw_name}",
                    icon="security" if "Auth" in mw_name else "filter_alt",
                    color="blue-9",
                    text_color="white",
                ).classes("font-medium")
                if idx < len(middlewares):
                    ui.icon("arrow_forward", size="sm")
            ui.icon("arrow_forward", size="sm")
            ui.chip(
                "Handler Execution",
                icon="play_circle",
                color="green-9",
                text_color="white",
            ).classes("font-bold")
    else:
        ui.label("No active middlewares attached to CommandBus.").classes(
            "hx-empty-label"
        )


async def _dispatch_ping(
    ping_value: str,
    container: ContainerPort,
    pipeline: ExecutionPipelinePort | None,
    middlewares: list[Any],
    log_output: Any,
) -> None:
    """Execute ping dispatch across pipeline and log output."""
    log_output.push(f"➡️ [DISPATCH] PingDemoCommand(message='{ping_value}')")
    for mw in middlewares:
        log_output.push(
            f"   ↳ [MIDDLEWARE] Intercepting through {type(mw).__name__}..."
        )

    try:
        active_pipeline = pipeline or _resolve_pipeline_from_container(container)
        if active_pipeline is not None:
            cmd_cls = _find_ping_command(container, active_pipeline)
            if cmd_cls is not None:
                cmd_instance = cmd_cls.model_validate({"message": ping_value})
                res = active_pipeline.execute(cmd_instance)
            else:
                res = active_pipeline.execute_by_name(
                    "PingDemoCommand", {"message": ping_value}
                )
            log_output.push(f"✅ [SUCCESS] Result: {res}")
        else:
            log_output.push(
                "⚠️ [WARNING] ExecutionPipeline instance not directly bound."
            )
    except Exception as exc:
        log_output.push(f"❌ [ERROR] Execution failed: {exc}")


def _render_live_runner(
    container: ContainerPort,
    pipeline: ExecutionPipelinePort | None,
    middlewares: list[Any],
) -> None:
    """Render interactive test runner card for ping command dispatch."""
    from nicegui import ui

    ui.label("Interactive Pipeline Execution").classes("hx-section-heading")
    with ui.card().classes("hx-card"):
        ui.label("Dispatch PingDemoCommand across the middleware pipeline:").classes(
            "hx-subtext"
        )
        with ui.row().classes("items-center flex-wrap gap-3 w-full"):
            ping_input = ui.input(
                label="Message Payload", value="Hello from Hexastack DevTools!"
            ).classes("flex-grow")
            log_output = ui.log(max_lines=10).classes("hx-log-console")

            async def _run_ping() -> None:
                await _dispatch_ping(
                    str(ping_input.value),
                    container,
                    pipeline,
                    middlewares,
                    log_output,
                )

            ui.button(
                "Dispatch Ping Command", on_click=_run_ping, icon="send", color="blue-9"
            ).classes("text-white font-medium shadow-sm")


def _render_cqrs_tab(
    container: ContainerPort, pipeline: ExecutionPipelinePort | None = None
) -> None:
    """Render the CQRS tab panel showing registered messages, middleware pipeline, and live runner."""
    from hexastack_cqrs.ports.buses import CommandBusPort

    _render_cqrs_messages(container)
    cmd_bus = container.resolve(CommandBusPort) if CommandBusPort in container else None
    middlewares = getattr(cmd_bus, "_middleware", []) if cmd_bus else []
    _render_middleware_chain(middlewares)
    _render_live_runner(container, pipeline, middlewares)
