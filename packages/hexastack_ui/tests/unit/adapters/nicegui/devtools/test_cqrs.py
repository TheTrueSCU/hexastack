"""Unit tests for NiceGUI DevTools CQRS inspection and live runner."""

from dataclasses import dataclass
from typing import Any
from unittest.mock import MagicMock

import pytest
from nicegui import Client, ui
from nicegui.page import page
from rodi import Container

from hexastack_core.domain import Command, Query
from hexastack_core.domain.command import Command as BaseCmd
from hexastack_core.domain.query import Query as BaseQry
from hexastack_cqrs.infra.middleware.correlation import CorrelationMiddleware
from hexastack_cqrs.infra.registries.command import CommandRegistry
from hexastack_cqrs.infra.registries.query import QueryRegistry
from hexastack_cqrs.ports.buses import CommandBusPort
from hexastack_cqrs.ports.pipeline import ExecutionPipelinePort
from hexastack_ui.adapters.nicegui.devtools.cqrs import (
    _dispatch_ping,
    _render_cqrs_messages,
    _render_cqrs_tab,
    _render_live_runner,
    _render_middleware_chain,
)


def test_render_cqrs_tab_and_helpers():
    """Verify CQRS rendering helpers execute cleanly across container states."""
    client = Client(page("/test-render-cqrs-tabs"))
    with client.layout.default_slot:
        empty_container = Container()
        _render_cqrs_messages(empty_container)
        _render_middleware_chain([])
        _render_live_runner(empty_container, None, [])
        _render_cqrs_tab(empty_container, None)

        container = Container()
        cmd_reg = CommandRegistry()
        qry_reg = QueryRegistry()

        class PlainCmd(BaseCmd):
            pass

        class PlainQry(BaseQry):
            pass

        cmd_reg.register(PlainCmd)
        qry_reg.register(PlainQry)

        container.add_instance(cmd_reg, declared_class=CommandRegistry)
        container.add_instance(qry_reg, declared_class=QueryRegistry)

        cmd_bus_mock = MagicMock()
        mw = CorrelationMiddleware()
        cmd_bus_mock._middleware = [mw]
        container.add_instance(cmd_bus_mock, declared_class=CommandBusPort)

        pipeline_mock = MagicMock(spec=ExecutionPipelinePort)
        pipeline_mock.execute = MagicMock(return_value="executed-ok")

        class AuthTestMiddleware:
            pass

        _render_cqrs_messages(container)
        _render_middleware_chain([mw, AuthTestMiddleware()])
        _render_live_runner(container, pipeline_mock, [mw])
        _render_cqrs_tab(container, pipeline=pipeline_mock)


@pytest.mark.anyio
async def test_dispatch_ping_direct():
    """Verify _dispatch_ping handles all resolution branches and log formats."""
    log_output = MagicMock()

    container = Container()
    creg = CommandRegistry()

    @dataclass(frozen=True)
    class PingDemoCommand(Command):
        message: str = ""

    creg.register(PingDemoCommand)
    container.add_instance(creg, declared_class=CommandRegistry)

    pipeline = MagicMock(spec=ExecutionPipelinePort)
    pipeline.execute = MagicMock(return_value="PONG: Direct")
    container.add_instance(pipeline, declared_class=ExecutionPipelinePort)

    class AuthTraceMiddleware:
        pass

    await _dispatch_ping("hello", container, None, [AuthTraceMiddleware()], log_output)
    pipeline.execute.assert_called_once()
    assert (
        log_output.push.call_args_list[0][0][0]
        == "➡️ [DISPATCH] PingDemoCommand(message='hello')"
    )
    assert (
        log_output.push.call_args_list[1][0][0]
        == "   ↳ [MIDDLEWARE] Intercepting through AuthTraceMiddleware..."
    )
    assert (
        log_output.push.call_args_list[2][0][0] == "✅ [SUCCESS] Result: PONG: Direct"
    )

    log_output.reset_mock()
    pipeline_direct = MagicMock(spec=ExecutionPipelinePort)
    pipeline_direct.execute_by_name = MagicMock(return_value="PONG: DirectName")
    await _dispatch_ping("hello", Container(), pipeline_direct, [], log_output)
    pipeline_direct.execute_by_name.assert_called_once_with(
        "PingDemoCommand", {"message": "hello"}
    )
    assert (
        log_output.push.call_args_list[0][0][0]
        == "➡️ [DISPATCH] PingDemoCommand(message='hello')"
    )
    assert (
        log_output.push.call_args_list[1][0][0]
        == "✅ [SUCCESS] Result: PONG: DirectName"
    )

    log_output.reset_mock()
    await _dispatch_ping("hello", Container(), None, [], log_output)
    assert (
        log_output.push.call_args_list[1][0][0]
        == "⚠️ [WARNING] ExecutionPipeline instance not directly bound."
    )

    log_output.reset_mock()
    pipeline_err = MagicMock(spec=ExecutionPipelinePort)
    pipeline_err.execute_by_name.side_effect = RuntimeError("DB connection dropped")
    await _dispatch_ping("fail", Container(), pipeline_err, [], log_output)
    assert (
        "❌ [ERROR] Execution failed: DB connection dropped"
        in log_output.push.call_args_list[-1][0][0]
    )


def test_render_middleware_chain_elements(monkeypatch):
    """Verify middleware chain chips, icons, and handler badge."""
    captured_chips: list[dict] = []
    orig_chip = ui.chip

    def mock_chip(text, *args, **kwargs):
        captured_chips.append({"text": text, **kwargs})
        return orig_chip(text, *args, **kwargs)

    monkeypatch.setattr(ui, "chip", mock_chip)

    class AuthBearerMiddleware:
        pass

    class TimingMiddleware:
        pass

    client = Client(page("/test-mw-chain"))
    with client.layout.default_slot:
        _render_middleware_chain([])
        _render_middleware_chain([AuthBearerMiddleware(), TimingMiddleware()])
        assert len(captured_chips) == 3
        assert captured_chips[0]["text"] == "1. AuthBearerMiddleware"
        assert captured_chips[0]["icon"] == "security"
        assert captured_chips[0]["color"] == "blue-9"
        assert captured_chips[0]["text_color"] == "white"

        assert captured_chips[1]["text"] == "2. TimingMiddleware"
        assert captured_chips[1]["icon"] == "filter_alt"

        assert captured_chips[2]["text"] == "Handler Execution"
        assert captured_chips[2]["icon"] == "play_circle"
        assert captured_chips[2]["color"] == "green-9"
        assert captured_chips[2]["text_color"] == "white"


def test_render_cqrs_messages_table_schema(monkeypatch):
    """Verify CQRS messages table columns, rows, and empty state."""
    captured_tables: list[dict] = []
    orig_table = ui.table

    def mock_table(*args, **kwargs):
        captured_tables.append(kwargs)
        return orig_table(*args, **kwargs)

    monkeypatch.setattr(ui, "table", mock_table)

    captured_labels: list[str] = []
    orig_label = ui.label

    def mock_label(text, *args, **kwargs):
        captured_labels.append(text)
        return orig_label(text, *args, **kwargs)

    monkeypatch.setattr(ui, "label", mock_label)

    client = Client(page("/test-cqrs-table"))
    with client.layout.default_slot:
        container = Container()
        cmd_reg = CommandRegistry()
        qry_reg = QueryRegistry()

        class AlphaCommand(BaseCmd):
            pass

        class BetaQuery(BaseQry):
            pass

        cmd_reg.register(AlphaCommand)
        qry_reg.register(BetaQuery)
        container.add_instance(cmd_reg, declared_class=CommandRegistry)
        container.add_instance(qry_reg, declared_class=QueryRegistry)

        _render_cqrs_messages(container)
        cqrs_table = captured_tables[-1]
        assert len(cqrs_table["columns"]) == 2
        assert cqrs_table["row_key"] == "name"
        assert cqrs_table["rows"] == [
            {"type": "Command", "name": "AlphaCommand"},
            {"type": "Query", "name": "BetaQuery"},
        ]

        _render_cqrs_messages(Container())
        assert "No CQRS messages registered in container." in captured_labels


@pytest.mark.anyio
async def test_dispatch_ping_validation_error():
    """Verify _dispatch_ping catches validation error and logs error message."""
    log_output = MagicMock()
    container = Container()
    creg = CommandRegistry()

    @dataclass(frozen=True)
    class PingStrictCommand(Command):
        number: int

    creg.register(PingStrictCommand)
    container.add_instance(creg, declared_class=CommandRegistry)

    pipeline = MagicMock(spec=ExecutionPipelinePort)
    container.add_instance(pipeline, declared_class=ExecutionPipelinePort)

    await _dispatch_ping("not_a_number", container, None, [], log_output)
    pipeline.execute.assert_not_called()
    assert any(
        "❌ [ERROR] Execution failed:" in call[0][0]
        for call in log_output.push.call_args_list
    )


@pytest.mark.anyio
async def test_devtools_with_execution_pipeline_port():
    """Verify devtools CQRS tab and ping with ExecutionPipelinePort."""

    @dataclass(frozen=True)
    class TestPingCommand(Command):
        message: str = ""

    @dataclass(frozen=True)
    class TestPingQuery(Query[str]):
        query_id: str = ""

    mock_port = MagicMock(spec=ExecutionPipelinePort)
    mock_port.get_registered_commands.return_value = {
        "TestPingCommand": TestPingCommand
    }
    mock_port.get_registered_queries.return_value = {"TestPingQuery": TestPingQuery}
    mock_port.execute.return_value = "PONG: Port"

    container = Container()
    container.add_instance(mock_port, declared_class=ExecutionPipelinePort)

    client = Client(page("/test-cqrs-port"))
    with client.layout.default_slot:
        _render_cqrs_messages(container)

    log_output = MagicMock()
    await _dispatch_ping("hello port", container, mock_port, [], log_output)
    mock_port.execute.assert_called_once()
    assert any("✅ [SUCCESS]" in call[0][0] for call in log_output.push.call_args_list)

    mock_port_fallback = MagicMock(spec=ExecutionPipelinePort)
    mock_port_fallback.get_registered_commands.return_value = {}
    mock_port_fallback.execute_by_name.return_value = "PONG: Name"
    container_fallback = Container()
    container_fallback.add_instance(
        mock_port_fallback, declared_class=ExecutionPipelinePort
    )
    log_output_fallback = MagicMock()
    await _dispatch_ping(
        "hello fallback",
        container_fallback,
        mock_port_fallback,
        [],
        log_output_fallback,
    )
    mock_port_fallback.execute_by_name.assert_called_once()


@pytest.mark.anyio
async def test_devtools_pipeline_subclass_resolution_and_exceptions():
    """Verify pipeline subclass lookup and resilience against registry errors."""

    class CustomPipeline(ExecutionPipelinePort):
        def execute(
            self,
            instance: Any,
            output_format: str | None = None,
        ) -> Any:
            return "executed"

        def execute_by_name(
            self,
            name: str,
            payload: dict[str, Any],
            output_format: str | None = None,
        ) -> Any:
            return "executed_by_name"

        def get_registered_commands(self) -> dict[str, type[Command]]:
            raise RuntimeError("commands unavailable")

        def get_registered_queries(self) -> dict[str, type[Query[Any]]]:
            raise RuntimeError("queries unavailable")

    custom_pipeline = CustomPipeline()
    container = Container()
    container.add_instance(custom_pipeline, declared_class=CustomPipeline)

    client = Client(page("/test-custom-pipeline"))
    with client.layout.default_slot:
        _render_cqrs_messages(container)

    log_output = MagicMock()
    await _dispatch_ping("ping", container, None, [], log_output)
    assert any("✅ [SUCCESS]" in call[0][0] for call in log_output.push.call_args_list)

    container_broken = Container()

    class BrokenCmdRegistry:
        @property
        def all(self) -> dict[str, Any]:
            raise RuntimeError("broken cmd all")

    class BrokenQryRegistry:
        @property
        def all(self) -> dict[str, Any]:
            raise RuntimeError("broken qry all")

    BrokenCmdRegistry.__name__ = "CommandRegistry"
    BrokenQryRegistry.__name__ = "QueryRegistry"

    cmd_broken = BrokenCmdRegistry()
    qry_broken = BrokenQryRegistry()
    container_broken.add_instance(cmd_broken, declared_class=BrokenCmdRegistry)
    container_broken.add_instance(qry_broken, declared_class=BrokenQryRegistry)

    with client.layout.default_slot:
        _render_cqrs_messages(container_broken)
