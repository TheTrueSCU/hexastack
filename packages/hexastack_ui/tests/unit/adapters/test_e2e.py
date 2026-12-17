"""Unit tests for hexastack_ui.adapters.e2e Playwright helpers."""

from __future__ import annotations

import pytest

from hexastack_ui.adapters.e2e import (
    assert_layout_geometry_invariants,
    assert_wcag_and_layout,
    run_axe_scan,
    wait_for_responsive_grid_mode,
    wait_for_ui_settle,
)

from .conftest import FakePage as _FakePage


async def test_run_axe_scan_injects_when_missing() -> None:
    """Verify run_axe_scan injects axe-core script when absent and parses JSON."""
    page = _FakePage(
        has_axe=False, violations=[{"id": "color-contrast", "impact": "serious"}]
    )
    res = await run_axe_scan(page)
    assert len(res) == 1
    assert page.calls == ["check_axe", "add_script", "wait_axe", "run_axe"]


async def test_assert_layout_geometry_invariants_waits_for_grid_after_settle() -> None:
    """Verify narrow viewports wait for responsive grid mode after UI settle."""
    page = _FakePage()
    await assert_layout_geometry_invariants(page, "Collateral", 667)
    assert page.calls == ["settle", "wait_grid", "settle", "layout"]

    desktop_page = _FakePage(
        layout_report={
            "scrollWidth": 1280,
            "innerWidth": 1280,
            "clipped": [],
            "undersized": [],
        }
    )
    await assert_layout_geometry_invariants(desktop_page, "Collateral", 1280)
    assert desktop_page.calls == ["settle", "layout"]


async def test_assert_layout_geometry_invariants_rejects_clipped_controls() -> None:
    """Verify clipped controls raise AssertionError."""
    page = _FakePage(
        layout_report={
            "scrollWidth": 667,
            "innerWidth": 667,
            "clipped": [{"label": "Promote", "left": 668, "right": 692}],
            "undersized": [],
        }
    )
    with pytest.raises(AssertionError, match="Controls clipped"):
        await assert_layout_geometry_invariants(page, "Collateral", 667)


async def test_assert_wcag_and_layout_rejects_critical_violations() -> None:
    """Verify assert_wcag_and_layout fails on critical/serious axe violations."""
    page = _FakePage(
        has_axe=True,
        violations=[{"id": "button-name", "impact": "critical"}],
    )
    await wait_for_ui_settle(page, ".q-card")
    await wait_for_responsive_grid_mode(page)
    with pytest.raises(AssertionError, match="Accessibility violations"):
        await assert_wcag_and_layout(page, "Collateral", 667)
