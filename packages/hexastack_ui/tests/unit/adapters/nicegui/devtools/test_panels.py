"""Unit tests for NiceGUI DevTools flags, container, and observability panels."""

from typing import Any
from unittest.mock import MagicMock

import pytest
from nicegui import Client, ui
from nicegui.page import page
from rodi import Container

from hexastack_core.adapters.feature_flags.in_memory import InMemoryFeatureFlagAdapter
from hexastack_core.ports.feature_flags import FeatureFlagPort
from hexastack_core.ports.logging import LoggingPort
from hexastack_cqrs.infra.registries.command import CommandRegistry
from hexastack_ui.adapters.nicegui.devtools.panels import (
    _render_container_tab,
    _render_flags_tab,
    _render_observability_tab,
)
from hexastack_ui.adapters.nicegui.page import resolve_static_dir


def test_render_panels_empty_and_populated():
    """Verify flags and container panels render cleanly across container states."""
    client = Client(page("/test-render-panels"))
    with client.layout.default_slot:
        empty_container = Container()
        _render_flags_tab(empty_container)
        _render_container_tab(empty_container)

        container = Container()
        flags_adapter = InMemoryFeatureFlagAdapter({"beta_feature": True, "limit": 100})
        container.add_instance(flags_adapter, declared_class=FeatureFlagPort)
        _render_flags_tab(container)
        _render_container_tab(container)


def test_render_panel_table_structures_and_schemas(monkeypatch):
    """Verify feature flag controls and DI container table structure."""
    captured_tables: list[dict] = []
    orig_table = ui.table

    def mock_table(*args, **kwargs):
        captured_tables.append(kwargs)
        return orig_table(*args, **kwargs)

    monkeypatch.setattr(ui, "table", mock_table)

    captured_switches: list[dict] = []
    orig_switch = ui.switch

    def mock_switch(*args, **kwargs):
        captured_switches.append(kwargs)
        return orig_switch(*args, **kwargs)

    monkeypatch.setattr(ui, "switch", mock_switch)

    captured_badges: list[dict] = []
    orig_badge = ui.badge

    def mock_badge(text, *args, **kwargs):
        captured_badges.append({"text": text, **kwargs})
        return orig_badge(text, *args, **kwargs)

    monkeypatch.setattr(ui, "badge", mock_badge)

    client = Client(page("/test-panel-schemas"))
    with client.layout.default_slot:
        container = Container()
        cmd_reg = CommandRegistry()
        container.add_instance(cmd_reg, declared_class=CommandRegistry)

        flags_adapter = InMemoryFeatureFlagAdapter({"feature_x": True, "quota": 42})
        container.add_instance(flags_adapter, declared_class=FeatureFlagPort)

        _render_flags_tab(container)
        assert len(captured_switches) == 1
        assert captured_switches[0]["value"] is True
        assert captured_switches[0]["text"] == "Enabled"

        on_change = captured_switches[0]["on_change"]
        change_event = MagicMock()
        change_event.value = False
        on_change(change_event)
        assert flags_adapter.is_enabled("feature_x") is False

        assert len(captured_badges) == 1
        assert captured_badges[0]["text"] == "42"

        _render_container_tab(container)
        container_table = captured_tables[-1]
        assert len(container_table["columns"]) == 3
        assert container_table["row_key"] == "service"
        assert any(r["service"] == "CommandRegistry" for r in container_table["rows"])

        captured_labels: list[str] = []
        orig_label = ui.label

        def mock_label(text, *args, **kwargs):
            captured_labels.append(text)
            return orig_label(text, *args, **kwargs)

        monkeypatch.setattr(ui, "label", mock_label)
        _render_container_tab(Container())
        assert "No direct services found in container introspection." in captured_labels


def test_observability_tab():
    """Verify observability tab renders Sentry health card across states."""
    client = Client(page("/test-render-obs-panel"))
    with client.layout.default_slot:
        _render_observability_tab(Container())

        sentry_c = Container()

        class MockSentryAdapter(LoggingPort):
            is_connected = True
            masked_dsn = "https://dummyk...123456"
            environment = "production"
            release = "hexastack@v0.10.1"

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
        _render_observability_tab(sentry_c)


def test_resolve_static_dir_and_sentry_env(monkeypatch: pytest.MonkeyPatch):
    """Verify resolve_static_dir and sentry environment fallback logic."""
    static_dir = resolve_static_dir()
    assert static_dir is None or static_dir.is_dir()

    monkeypatch.setenv(
        "SENTRY_DSN", "https://abcdef1234567890abcdef1234567890@sentry.io/12345"
    )
    container = Container()
    client = Client(page("/test-sentry-card-env"))
    with client.layout.default_slot:
        _render_observability_tab(container)

    monkeypatch.setattr(
        "importlib.resources.files",
        MagicMock(side_effect=ModuleNotFoundError("package not found")),
    )
    fallback_dir = resolve_static_dir()
    assert fallback_dir is None or fallback_dir.is_dir()
