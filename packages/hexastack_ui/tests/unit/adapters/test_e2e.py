"""Unit tests for hexastack_ui.adapters.e2e Playwright helpers."""

from __future__ import annotations

import pytest

from hexastack_ui.adapters.e2e import (
    assert_layout_geometry_invariants,
    assert_wcag_and_layout,
    run_axe_scan,
    switch_view_and_wait,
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


class _FakeLocator:
    def __init__(self, name: str) -> None:
        self.name = name
        self.clicks = 0

    def click(self) -> None:
        self.clicks += 1


class _FakeNarrator:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str | None]] = []

    def click(self, target: _FakeLocator, caption: str | None = None) -> None:
        target.click()
        self.calls.append((target.name, caption))


class _FakeExpectation:
    def __init__(self, fail_times: int, timeouts: list[int]) -> None:
        self._fail_times = fail_times
        self._timeouts = timeouts
        self._attempts = 0

    def to_be_visible(self, *, timeout: int) -> None:
        self._timeouts.append(timeout)
        self._attempts += 1
        if self._attempts <= self._fail_times:
            raise AssertionError("not visible yet")


def test_switch_view_and_wait_uses_narrator_and_caption() -> None:
    """Verify switch_view_and_wait delegates initial click to narrator with caption."""
    tab = _FakeLocator("Workflows")
    ready = _FakeLocator("Graph")
    narrator = _FakeNarrator()
    timeouts: list[int] = []
    expectation = _FakeExpectation(fail_times=0, timeouts=timeouts)

    switch_view_and_wait(
        tab,
        ready,
        narrator=narrator,
        caption="Opening Workflows",
        expect_fn=lambda _: expectation,
        timeout_ms=12000,
    )

    assert narrator.calls == [("Workflows", "Opening Workflows")]
    assert tab.clicks == 1
    assert timeouts == [6000]


def test_switch_view_and_wait_uses_narrator_without_caption() -> None:
    """Verify switch_view_and_wait calls narrator.click without caption when omitted."""
    tab = _FakeLocator("Flags")
    ready = _FakeLocator("Active Flags")
    narrator = _FakeNarrator()
    timeouts: list[int] = []
    expectation = _FakeExpectation(fail_times=0, timeouts=timeouts)

    switch_view_and_wait(
        tab,
        ready,
        narrator=narrator,
        expect_fn=lambda _: expectation,
        timeout_ms=4000,
    )

    assert narrator.calls == [("Flags", None)]
    assert timeouts == [3000]


def test_switch_view_and_wait_retries_click_once_on_assertion_error() -> None:
    """Verify switch_view_and_wait retries target.click() once when first wait fails."""
    tab = _FakeLocator("Topology")
    ready = _FakeLocator("Topology Card")
    click_calls: list[str] = []
    timeouts: list[int] = []
    expectation = _FakeExpectation(fail_times=1, timeouts=timeouts)

    switch_view_and_wait(
        tab,
        ready,
        click_fn=lambda loc: (click_calls.append(loc.name), loc.click()),
        expect_fn=lambda _: expectation,
        timeout_ms=10000,
    )

    assert click_calls == ["Topology"]
    assert tab.clicks == 2
    assert timeouts == [5000, 10000]


def test_switch_view_and_wait_falls_back_to_direct_click() -> None:
    """Verify switch_view_and_wait calls target.click() when narrator and click_fn are None."""
    tab = _FakeLocator("DI")
    ready = _FakeLocator("Services")
    timeouts: list[int] = []
    expectation = _FakeExpectation(fail_times=2, timeouts=timeouts)

    with pytest.raises(AssertionError, match="not visible yet"):
        switch_view_and_wait(
            tab,
            ready,
            expect_fn=lambda _: expectation,
            timeout_ms=8000,
        )

    assert tab.clicks == 2
    assert timeouts == [4000, 8000]
