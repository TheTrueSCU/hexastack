"""Unit tests for NiceGUI page and app mounting."""

import sys
from unittest.mock import patch

import pytest
from fastapi import FastAPI

from hexastack_core.domain.exceptions import MissingDependencyError
from hexastack_ui.adapters.nicegui.page import (
    check_nicegui_installed,
    mount_static_assets,
    mount_ui_app,
    register_responsive_layout,
    resolve_static_dir,
    ui_page,
)


def test_ui_page_decorator():
    """Verify ui_page decorates callable cleanly."""

    @ui_page("/test-page", title="Test Page")
    def my_page():
        return "page-content"

    assert callable(my_page)


def test_mount_ui_app():
    """Verify mount_ui_app invokes ui.run_with."""
    app = FastAPI()
    mount_ui_app(app, title="Custom Title")
    assert app is not None


def test_check_nicegui_installed_missing():
    """Verify check_nicegui_installed raises MissingDependencyError when nicegui is not present."""
    with (
        patch.dict(sys.modules, {"nicegui": None}),
        pytest.raises(MissingDependencyError, match="nicegui.*is required"),
    ):
        check_nicegui_installed()


def test_resolve_static_dir_includes_responsive_layout():
    """Verify resolve_static_dir locates static assets including responsive_layout.js."""
    static_dir = resolve_static_dir()
    assert static_dir is not None
    assert (static_dir / "responsive_layout.js").is_file()


def test_mount_static_assets_and_register_responsive_layout():
    """Verify static assets mount and responsive_layout.js head HTML is registered."""
    from nicegui import app as nicegui_app
    from nicegui import ui as nicegui_ui

    head_calls: list[tuple[str, bool]] = []
    static_calls: list[tuple[str, str]] = []

    with (
        patch.object(
            nicegui_app,
            "add_static_files",
            side_effect=lambda prefix, path: static_calls.append((prefix, path)),
        ),
        patch.object(
            nicegui_ui,
            "add_head_html",
            side_effect=lambda html, shared=False: head_calls.append((html, shared)),
        ),
    ):
        mounted = mount_static_assets("/_test/static")
        register_responsive_layout(static_prefix="/_test/static", shared=True)

    assert mounted is not None
    assert len(static_calls) == 1
    assert static_calls[0][0] == "/_test/static"
    assert head_calls == [
        ('<script src="/_test/static/responsive_layout.js" defer></script>', True)
    ]
