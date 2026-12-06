"""Unit tests for shared responsive UI layout primitives in `components.py`."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from hexastack_ui.adapters.nicegui import components as comp_mod


def test_toolbar_row_and_action_group_row_apply_flex_wrap(
    monkeypatch: Any, fake_row: Any
) -> None:
    """Verify toolbar_row and action_group_row apply flex-wrap and gap-2 classes."""
    rows: list[Any] = []

    def _make_row() -> Any:
        row = fake_row()
        rows.append(row)
        return row

    monkeypatch.setattr(comp_mod, "ui", SimpleNamespace(row=_make_row))

    with comp_mod.toolbar_row("mt-4"):
        pass
    with comp_mod.action_group_row("justify-end"):
        pass

    assert len(rows) == 2
    assert "flex-wrap" in rows[0].recorded_classes[0]
    assert "gap-2" in rows[0].recorded_classes[0]
    assert "mt-4" in rows[0].recorded_classes[0]
    assert "flex-wrap" in rows[1].recorded_classes[0]
    assert "gap-2" in rows[1].recorded_classes[0]
    assert "justify-end" in rows[1].recorded_classes[0]


def test_render_kv_strip_renders_pairs_and_skips_empty(
    monkeypatch: Any, fake_row: Any, fake_el: Any
) -> None:
    """Verify render_kv_strip emits key-value labels and is a no-op when empty."""
    labels: list[str] = []
    rows: list[Any] = []

    def _make_row() -> Any:
        row = fake_row()
        rows.append(row)
        return row

    def _label(text: str) -> Any:
        labels.append(text)
        return fake_el()

    monkeypatch.setattr(
        comp_mod,
        "ui",
        SimpleNamespace(row=_make_row, label=_label),
    )

    comp_mod.render_kv_strip([])
    assert labels == []

    comp_mod.render_kv_strip([("Desired", 2), ("Ready", "1")])
    assert labels == ["Desired:", "2", "Ready:", "1"]
    assert any("flex-wrap" in cls for row in rows for cls in row.recorded_classes)


def test_configure_responsive_drawer_adds_props_and_class(fake_dialog) -> None:
    """Verify configure_responsive_drawer attaches position/full-height and hq-mobile-dialog."""
    dlg = fake_dialog()
    res = comp_mod.configure_responsive_drawer(dlg)
    assert res is dlg
    assert dlg.recorded_props == ["position=right full-height"]
    assert dlg.recorded_classes == ["hq-mobile-dialog"]
