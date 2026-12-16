"""Unit tests for NiceGUI DevTools Mermaid topology generator."""

from dataclasses import dataclass
from typing import Any
from unittest.mock import MagicMock

from nicegui import Client
from nicegui.page import page
from rodi import Container

from hexastack_core.domain import Command, Query
from hexastack_core.ports.logging import LoggingPort
from hexastack_cqrs.infra.registries.command import CommandRegistry
from hexastack_cqrs.infra.registries.query import QueryRegistry
from hexastack_cqrs.ports.buses import CommandBusPort
from hexastack_cqrs.ports.pipeline import ExecutionPipelinePort
from hexastack_ui.adapters.nicegui.devtools.topology import (
    _build_mermaid_cqrs,
    _detect_sentry_presence,
    _render_topology_tab,
    generate_topology_mermaid,
)


def test_generate_topology_mermaid_empty():
    """Verify generate_topology_mermaid handles empty container cleanly."""
    empty_container = Container()
    mermaid_code = generate_topology_mermaid(empty_container)

    assert "graph LR" in mermaid_code
    assert 'Client["Client / Entrypoint"]' in mermaid_code
    assert 'Pipeline["Execution Pipeline"]' in mermaid_code
    assert (
        'Pipeline --> EmptyServices["DI Container (No services registered)"]'
        in mermaid_code
    )


def test_generate_topology_mermaid_populated():
    """Verify generate_topology_mermaid links middlewares, messages, and ports."""
    container = Container()
    cmd_reg = CommandRegistry()
    qry_reg = QueryRegistry()

    @dataclass(frozen=True)
    class CreateOrderCommand(Command):
        order_id: str

    @dataclass(frozen=True)
    class GetOrderQuery(Query[dict[str, Any]]):
        order_id: str

    cmd_reg.register(CreateOrderCommand)
    qry_reg.register(GetOrderQuery)
    container.add_instance(cmd_reg, declared_class=CommandRegistry)
    container.add_instance(qry_reg, declared_class=QueryRegistry)

    class TraceMiddleware:
        pass

    class MetricsMiddleware:
        pass

    cmd_bus = MagicMock()
    cmd_bus._middleware = [TraceMiddleware(), MetricsMiddleware()]
    container.add_instance(cmd_bus, declared_class=CommandBusPort)

    class FakeEventBusPort:
        pass

    class FakeFeatureFlagPort:
        pass

    class FakeOrderRepository:
        pass

    class FakeCachePort:
        pass

    container.add_instance(FakeEventBusPort(), declared_class=FakeEventBusPort)
    container.add_instance(FakeFeatureFlagPort(), declared_class=FakeFeatureFlagPort)
    container.add_instance(FakeOrderRepository(), declared_class=FakeOrderRepository)
    container.add_instance(FakeCachePort(), declared_class=FakeCachePort)

    mermaid_code = generate_topology_mermaid(container)

    assert "MW1" in mermaid_code
    assert "MW2" in mermaid_code
    assert "Commands (CreateOrderCommand)" in mermaid_code
    assert "Queries (GetOrderQuery)" in mermaid_code
    assert 'Flags["Feature Flag Port"]' in mermaid_code
    assert 'EventBus["Distributed Event Bus"]' in mermaid_code
    assert 'Storage["Persistence / Repositories"]' in mermaid_code
    assert 'Cache["Cache & Lock Ports"]' in mermaid_code


def test_generate_topology_mermaid_thresholds():
    """Verify generate_topology_mermaid handles large registries and port fallbacks."""
    container = Container()
    cmd_reg = CommandRegistry()
    qry_reg = QueryRegistry()

    for idx in range(5):
        cmd_type = type(f"Command{idx}", (Command,), {})
        qry_type = type(f"Query{idx}", (Query,), {})
        cmd_reg.register(cmd_type)  # type: ignore[arg-type]
        qry_reg.register(qry_type)  # type: ignore[arg-type]

    container.add_instance(cmd_reg, declared_class=CommandRegistry)
    container.add_instance(qry_reg, declared_class=QueryRegistry)

    mermaid_code = generate_topology_mermaid(container)
    assert "Commands (5 registered)" in mermaid_code
    assert "Queries (5 registered)" in mermaid_code

    empty_cqrs_container = Container()

    class FakeEventBusAdapter:
        pass

    class FakeDatabaseUnitOfWork:
        pass

    empty_cqrs_container.add_instance(
        FakeEventBusAdapter(), declared_class=FakeEventBusAdapter
    )
    empty_cqrs_container.add_instance(
        FakeDatabaseUnitOfWork(), declared_class=FakeDatabaseUnitOfWork
    )

    mermaid_code_fallback = generate_topology_mermaid(empty_cqrs_container)
    assert "Pipeline -.-> EventBus" in mermaid_code_fallback
    assert "Pipeline --> Storage" in mermaid_code_fallback


def test_topology_tab_and_sentry_detection():
    """Verify topology tab renders and detects Sentry and pipeline CQRS."""
    client = Client(page("/test-render-topology"))
    with client.layout.default_slot:
        _render_topology_tab(Container(), None)

        sentry_c = Container()

        class MockSentryAdapter(LoggingPort):
            is_connected = True

            def debug(self, message: str, extra: Any = None) -> None:
                pass

            def info(self, message: str, extra: Any = None) -> None:
                pass

            def warning(self, message: str, extra: Any = None) -> None:
                pass

            def error(
                self,
                message: str,
                extra: Any = None,
                exc: Exception | None = None,
            ) -> None:
                pass

            def critical(
                self,
                message: str,
                extra: Any = None,
                exc: Exception | None = None,
            ) -> None:
                pass

        sentry_c.add_instance(MockSentryAdapter(), declared_class=LoggingPort)
        mermaid_code = generate_topology_mermaid(sentry_c)
        assert 'Pipeline -.-> Sentry["Sentry Error Reporting"]' in mermaid_code
        assert _detect_sentry_presence(Container(), ["SentryLoggingAdapter"]) is True

        mock_port = MagicMock(spec=ExecutionPipelinePort)
        mock_port.get_registered_commands.return_value = {"PingCmd": Command}
        mock_port.get_registered_queries.return_value = {"PingQry": Query}
        port_container = Container()
        port_container.add_instance(mock_port, declared_class=ExecutionPipelinePort)
        lines: list[str] = []
        has_cqrs, cmds, qrys = _build_mermaid_cqrs(port_container, lines)
        assert has_cqrs is True
        assert len(cmds) == 1
        assert len(qrys) == 1
