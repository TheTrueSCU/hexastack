"""Top-level FastAPI mounting and tab shell for NiceGUI DevTools.

Notes/Architectural Intent:
    Composes the DevTools header, tabs, and panel renderers and exposes
    mount_devtools_dashboard for FastAPI applications.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from hexastack_core.ports.container import ContainerPort
from hexastack_cqrs.ports.pipeline import ExecutionPipelinePort
from hexastack_ui.adapters.nicegui.devtools.cqrs import _render_cqrs_tab
from hexastack_ui.adapters.nicegui.devtools.panels import (
    _render_container_tab,
    _render_flags_tab,
    _render_observability_tab,
)
from hexastack_ui.adapters.nicegui.devtools.topology import _render_topology_tab
from hexastack_ui.adapters.nicegui.devtools.workflows import _render_workflow_tab
from hexastack_ui.adapters.nicegui.page import (
    check_nicegui_installed,
    mount_static_assets,
    mount_ui_app,
    register_responsive_layout,
)

if TYPE_CHECKING:
    from fastapi import FastAPI

__all__ = ["mount_devtools_dashboard"]


def _render_devtools_content(
    container: ContainerPort,
    pipeline: ExecutionPipelinePort | None,
    title: str,
) -> None:
    """Render the full DevTools dashboard UI components."""
    from nicegui import ui

    ui.add_head_html(
        '<link rel="stylesheet" type="text/css" href="/_hexastack/ui/static/devtools.css">'
    )
    register_responsive_layout(static_prefix="/_hexastack/ui/static")

    with ui.header().classes("hx-header"):
        with ui.row().classes("hx-header-title"):
            ui.icon("layers", size="md").classes("text-blue-400")
            ui.label(title).classes("hx-header-text")
        ui.badge("v0.3.0", color="blue-10").classes("text-xs font-semibold text-white")

    with ui.tabs().classes("w-full bg-slate-100 dark:bg-slate-800") as tabs:
        tab_cqrs = ui.tab("CQRS Registry", icon="bolt")
        tab_workflows = ui.tab("Workflows", icon="account_tree")
        tab_flags = ui.tab("Feature Flags", icon="toggle_on")
        tab_container = ui.tab("DI Container", icon="hub")
        tab_observability = ui.tab("Observability", icon="monitor_heart")
        tab_topology = ui.tab("Resource Topology", icon="schema")

    with ui.tab_panels(tabs, value=tab_cqrs).classes("w-full p-2 sm:p-6"):
        with ui.tab_panel(tab_cqrs):
            _render_cqrs_tab(container, pipeline=pipeline)

        with ui.tab_panel(tab_workflows):
            _render_workflow_tab(container)

        with ui.tab_panel(tab_flags):
            _render_flags_tab(container)

        with ui.tab_panel(tab_container):
            _render_container_tab(container)

        with ui.tab_panel(tab_observability):
            _render_observability_tab(container)

        with ui.tab_panel(tab_topology):
            _render_topology_tab(container, pipeline=pipeline)


def mount_devtools_dashboard(
    app: FastAPI,
    container: ContainerPort,
    pipeline: ExecutionPipelinePort | None = None,
    *,
    path: str = "/_devtools",
    title: str = "Hexastack DevTools",
) -> None:
    """Mount the default Hexastack interactive DevTools dashboard on FastAPI.

    Args:
        app: Target FastAPI application.
        container: Application ContainerPort instance.
        pipeline: Optional ExecutionPipelinePort instance.
        path: URL path where the dashboard is mounted (default '/_devtools').
        title: Dashboard page title.

    Returns:
        None.

    Raises:
        MissingDependencyError: If NiceGUI is not installed.

    Notes/Architectural Intent:
        Renders a rich developer console inspecting CQRS buses, feature flags,
        and DI container services built entirely using the NiceGUI primitives.
    """
    check_nicegui_installed()
    from nicegui import ui

    mount_static_assets("/_hexastack/ui/static")

    mount_ui_app(app, title=title)

    @ui.page(path, title=title)
    def devtools_page():
        _render_devtools_content(container, pipeline, title)
