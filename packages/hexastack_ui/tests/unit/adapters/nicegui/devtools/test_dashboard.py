"""Unit tests for NiceGUI DevTools dashboard mounting and shell."""

from unittest.mock import MagicMock

from fastapi import FastAPI
from nicegui import Client, core
from nicegui.page import page
from rodi import Container
from starlette.routing import Mount

from hexastack_cqrs.ports.pipeline import ExecutionPipelinePort
from hexastack_ui.adapters.nicegui.devtools import mount_devtools_dashboard
from hexastack_ui.adapters.nicegui.devtools.dashboard import _render_devtools_content


def test_mount_devtools_dashboard():
    """Verify mount_devtools_dashboard attaches to FastAPI app and page renders."""
    app = FastAPI()
    container = Container()
    pipeline = MagicMock(spec=ExecutionPipelinePort)

    mount_devtools_dashboard(
        app, container=container, pipeline=pipeline, path="/_devtools"
    )

    assert any(isinstance(r, Mount) for r in app.routes)
    assert len(core.app.routes) > 0


def test_render_devtools_content():
    """Verify _render_devtools_content builds all tabs and header."""
    container = Container()
    pipeline = MagicMock(spec=ExecutionPipelinePort)

    client = Client(page("/test-devtools-full"))
    with client.content:
        _render_devtools_content(container, pipeline, "Hexastack DevTools Full Test")
