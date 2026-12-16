"""Feature flags, DI container, and observability panels for NiceGUI DevTools.

Notes/Architectural Intent:
    Provides read/write feature flag controls, DI container service introspection,
    and Sentry/logging observability status panels.
"""

from __future__ import annotations

import os
from typing import Any

from hexastack_core.ports.container import ContainerPort
from hexastack_ui.adapters.nicegui.tables import (
    build_mobile_card_slot,
    create_responsive_table,
)


def _render_flag_row(
    flag_key: str,
    flag_val: Any,
    set_flag_fn: Any,
    log_output: Any,
) -> None:
    """Render a single feature flag row with hot-swapping switch or badge."""
    from nicegui import ui

    with ui.row().classes(
        "w-full items-center justify-between flex-wrap gap-2 py-2 border-b border-slate-200 dark:border-slate-700"
    ):
        with ui.column().classes("gap-1"):
            ui.label(flag_key).classes(
                "font-mono font-medium text-slate-900 dark:text-slate-100"
            )
            type_name = type(flag_val).__name__
            ui.label(f"Type: {type_name}").classes(
                "text-xs text-slate-600 dark:text-slate-400"
            )

        if isinstance(flag_val, bool):

            def _on_change(e: Any) -> None:
                new_val = bool(e.value)
                if callable(set_flag_fn):
                    set_flag_fn(flag_key, new_val)
                    log_output.push(
                        f"🔄 [HOT-SWAP] Feature flag '{flag_key}' toggled to {new_val}"
                    )
                    ui.notify(
                        f"Flag '{flag_key}' set to {new_val}",
                        color="green-10",
                    )

            ui.switch(
                text="Enabled" if flag_val else "Disabled",
                value=flag_val,
                on_change=_on_change,
            ).classes("text-sm").props(f'aria-label="Toggle {flag_key}"')
        else:
            ui.badge(str(flag_val), color="blue-grey").classes("font-mono text-sm")


def _render_flags_tab(container: ContainerPort) -> None:
    """Render the feature flags tab panel showing active flags and hot-swap controls."""
    from nicegui import ui

    from hexastack_core.ports.feature_flags import FeatureFlagPort

    ui.label("Active Feature Flags").classes("hx-section-heading")
    ui.label(
        "Evaluate and hot-swap feature flags live without requiring application restarts."
    ).classes("hx-subtext")

    flags_adapter = (
        container.resolve(FeatureFlagPort) if FeatureFlagPort in container else None
    )

    get_all_fn = getattr(flags_adapter, "get_all_flags", None)
    set_flag_fn = getattr(flags_adapter, "set_flag", None)

    if callable(get_all_fn):
        flags_data: dict[str, Any] = get_all_fn()
        if flags_data:
            with ui.card().classes("hx-card w-full p-4"):
                log_output = ui.log(max_lines=10).classes("hx-log-console mb-4")
                for k, v in flags_data.items():
                    _render_flag_row(k, v, set_flag_fn, log_output)
        else:
            ui.label("No feature flags currently configured in provider.").classes(
                "hx-empty-label"
            )
    else:
        ui.label(
            "Feature flag provider not available or does not support listing."
        ).classes("hx-empty-label")


def _render_container_tab(container: ContainerPort) -> None:
    """Render the DI container tab panel showing registered services."""
    from nicegui import ui

    ui.label("Dependency Injection Services").classes("hx-section-heading")

    service_map = getattr(container, "_map", {})
    services: list[dict[str, str]] = []

    for cls, resolver in service_map.items():
        service_name = getattr(cls, "__qualname__", getattr(cls, "__name__", str(cls)))
        module_name = getattr(cls, "__module__", "")
        resolver_desc = str(resolver).strip("<>")

        services.append(
            {
                "service": service_name,
                "module": module_name,
                "resolver": resolver_desc,
            }
        )

    services.sort(key=lambda s: s["service"])

    if services:
        create_responsive_table(
            columns=[
                {
                    "name": "service",
                    "label": "Registered Port / Service",
                    "field": "service",
                    "sortable": True,
                },
                {
                    "name": "module",
                    "label": "Module",
                    "field": "module",
                    "sortable": True,
                },
                {
                    "name": "resolver",
                    "label": "Binding / Lifetime",
                    "field": "resolver",
                    "sortable": True,
                },
            ],
            rows=services,
            row_key="service",
            secondary_columns=("resolver",),
            pagination={"rowsPerPage": 10},
            classes="w-full",
            props="wrap-cells",
            mobile_card_slot=build_mobile_card_slot(
                title_expr="props.row.service",
                subtitle_expr="props.row.module",
                exclude_fields=("service", "module"),
            ),
        )
    else:
        ui.label("No direct services found in container introspection.").classes(
            "hx-empty-label"
        )


def _render_observability_tab(container: ContainerPort) -> None:
    """Render telemetry, structured logging, and Sentry observability status."""
    from nicegui import ui

    from hexastack_core.ports.logging import LoggingPort

    ui.label("Telemetry & Observability").classes("hx-section-heading")
    ui.label(
        "Real-time diagnostic health and remote error reporting configuration."
    ).classes("hx-subtext")

    logger = container.resolve(LoggingPort) if LoggingPort in container else None
    is_sentry = hasattr(logger, "is_connected") or (
        logger is not None and "Sentry" in type(logger).__name__
    )
    is_connected = bool(getattr(logger, "is_connected", False)) if is_sentry else False
    masked_dsn = getattr(logger, "masked_dsn", None)
    if not masked_dsn and os.getenv("SENTRY_DSN"):
        raw_dsn = os.getenv("SENTRY_DSN", "")
        masked_dsn = f"{raw_dsn[:16]}...{raw_dsn[-8:]}" if len(raw_dsn) > 24 else "***"
        is_connected = True

    environment = getattr(
        logger, "environment", os.getenv("SENTRY_ENVIRONMENT", "development")
    )
    release = getattr(
        logger, "release", os.getenv("SENTRY_RELEASE", "hexastack@v0.10.1")
    )

    with ui.row().classes("w-full gap-4 flex-wrap mb-6"):
        with ui.card().classes("hx-card flex-1 min-w-[240px] sm:min-w-[280px] p-4"):
            with ui.row().classes(
                "items-center justify-between flex-wrap gap-2 w-full mb-2"
            ):
                ui.label("Sentry Error Tracking").classes(
                    "text-base font-bold text-slate-900 dark:text-white"
                )
                if is_connected:
                    ui.chip(
                        "Connected",
                        icon="check_circle",
                        color="green-9",
                        text_color="white",
                    )
                else:
                    ui.chip(
                        "Not Configured",
                        icon="error_outline",
                        color="grey-9",
                        text_color="white",
                    )

            ui.label(f"Active Environment: {environment}").classes(
                "text-sm text-slate-700 dark:text-slate-300"
            )
            ui.label(f"Release Tag: {release}").classes(
                "text-sm text-slate-700 dark:text-slate-300"
            )
            ui.label(f"DSN: {masked_dsn or 'None (set SENTRY_DSN in .env)'}").classes(
                "text-xs text-slate-500 font-mono mt-2"
            )

        with ui.card().classes("hx-card flex-1 min-w-[240px] sm:min-w-[280px] p-4"):
            ui.label("Active Logging Engine").classes(
                "text-base font-bold text-slate-900 dark:text-white mb-2"
            )
            logger_name = type(logger).__name__ if logger else "Not Bound"
            ui.label(f"Adapter: {logger_name}").classes(
                "text-sm text-slate-700 dark:text-slate-300"
            )
            inner = getattr(logger, "_inner", None)
            if inner:
                ui.label(f"Wrapped Logger: {type(inner).__name__}").classes(
                    "text-sm text-slate-500"
                )
