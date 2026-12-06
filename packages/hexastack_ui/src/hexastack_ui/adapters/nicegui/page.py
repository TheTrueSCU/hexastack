"""NiceGUI reactive page and mounting primitives.

Notes/Architectural Intent:
    Provides decorators and mounting functions for integrating NiceGUI with FastAPI/Starlette.
"""

from __future__ import annotations

import importlib.resources
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hexastack_core.utils import require_dependency

if TYPE_CHECKING:
    from hexastack_core.ports.logging import LoggingPort

__all__ = [
    "check_nicegui_installed",
    "mount_static_assets",
    "mount_ui_app",
    "register_responsive_layout",
    "resolve_static_dir",
    "ui_page",
]


def check_nicegui_installed() -> None:
    """Verify NiceGUI is available in runtime environment.

    Raises:
        MissingDependencyError: If NiceGUI is not installed.

    Notes/Architectural Intent:
        Enables lazy import error reporting with installation hints.
    """
    require_dependency(
        "nicegui",
        extra="nicegui",
        package="hexastack-ui",
        feature_name="NiceGUI DevTools",
    )


def ui_page(
    path: str,
    *,
    title: str | None = None,
    viewport: str | None = None,
    favicon: str | None = None,
    dark: bool | None = None,
    response_timeout: float = 3.0,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Declarative decorator registering a NiceGUI reactive UI page.

    Args:
        path: URL path for the page (e.g. '/dashboard', '/users').
        title: Optional browser tab title.
        viewport: Optional viewport meta tag string.
        favicon: Optional favicon path or URL.
        dark: Optional dark mode setting (True/False/None).
        response_timeout: Maximum seconds to wait for client connection response.

    Returns:
        Decorated page function.

    Raises:
        MissingDependencyError: If NiceGUI is not installed.

    Notes/Architectural Intent:
        Wraps `nicegui.ui.page` while cleanly decoupling application modules from
        direct NiceGUI hard dependency at module import time.
    """
    check_nicegui_installed()
    from nicegui import ui

    return ui.page(
        path,
        title=title,
        viewport=viewport,
        favicon=favicon,
        dark=dark,
        response_timeout=response_timeout,
    )


def mount_ui_app(
    app: Any,
    *,
    title: str = "Hexastack UI",
    viewport: str = "width=device-width, initial-scale=1",
    favicon: str | None = None,
    dark: bool | None = None,
) -> None:
    """Mount NiceGUI reactive engine onto an existing FastAPI/Starlette application instance.

    Args:
        app: Target FastAPI or Starlette application.
        title: Application default page title.
        viewport: Viewport meta tag.
        favicon: Optional favicon.
        dark: Dark mode preference.

    Returns:
        None.

    Raises:
        MissingDependencyError: If NiceGUI is not installed.

    Notes/Architectural Intent:
        Integrates NiceGUI's Socket.IO and static assets into the host server lifecycle.
    """
    check_nicegui_installed()
    from nicegui import ui

    ui.run_with(
        app,
        title=title,
        viewport=viewport,
        favicon=favicon,
        dark=dark,
    )


def resolve_static_dir(logger: LoggingPort | None = None) -> Path | None:
    """Resolve the NiceGUI static asset directory using importlib.resources.

    Args:
        logger: Optional ``LoggingPort`` instance for debug diagnostics.

    Returns:
        Path to the static directory if present, else ``None``.

    Raises:
        None.

    Notes/Architectural Intent:
        Supports both editable installs and packaged wheels without relying on
        hardcoded relative paths alone.
    """
    try:
        traversable = importlib.resources.files(
            "hexastack_ui.adapters.nicegui"
        ).joinpath("static")
        if traversable.is_dir():
            if isinstance(traversable, Path):
                return traversable
            candidate = Path(str(traversable))
            if candidate.is_dir():
                return candidate
    except (TypeError, FileNotFoundError, ModuleNotFoundError) as exc:
        if logger is not None:
            logger.debug(f"Could not resolve static dir via importlib.resources: {exc}")
    fallback = Path(__file__).parent / "static"
    return fallback if fallback.is_dir() else None


def mount_static_assets(static_prefix: str = "/_hexastack/ui/static") -> Path | None:
    """Mount ``hexastack_ui`` static assets (CSS and ``responsive_layout.js``) on NiceGUI.

    Args:
        static_prefix: URL prefix where static assets are served.

    Returns:
        Resolved static directory path if mounted, else ``None``.

    Raises:
        MissingDependencyError: If NiceGUI is not installed.

    Notes/Architectural Intent:
        Exposes ``devtools.css`` and ``responsive_layout.js`` for both
        built-in DevTools and downstream NiceGUI applications.
    """
    check_nicegui_installed()
    from nicegui import app as nicegui_app

    static_dir = resolve_static_dir()
    if static_dir is not None and static_dir.is_dir():
        nicegui_app.add_static_files(static_prefix, str(static_dir))
        return static_dir
    return None


def register_responsive_layout(
    *,
    static_prefix: str = "/_hexastack/ui/static",
    shared: bool = False,
) -> None:
    """Inject ``responsive_layout.js`` into the active NiceGUI page or app head.

    Args:
        static_prefix: URL prefix where ``responsive_layout.js`` is served.
        shared: When ``True``, registers the script globally across all pages
            via ``ui.add_head_html(..., shared=True)``.

    Returns:
        None.

    Raises:
        MissingDependencyError: If NiceGUI is not installed.

    Notes/Architectural Intent:
        Loads ``responsive_layout.js`` so ``.hq-responsive-table`` elements
        sync Quasar ``grid`` mode and ``.hq-mobile-dialog`` elements sync
        ``maximized`` mode reactively via ``matchMedia``.
    """
    check_nicegui_installed()
    from nicegui import ui

    prefix = static_prefix.rstrip("/")
    script_tag = f'<script src="{prefix}/responsive_layout.js" defer></script>'
    if shared:
        ui.add_head_html(script_tag, shared=True)
    else:
        ui.add_head_html(script_tag)
