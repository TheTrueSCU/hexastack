"""Shared fake Playwright Page fixture for hexastack_ui adapter tests."""

from __future__ import annotations

import json
from typing import Any

import pytest

from hexastack_ui.adapters.e2e import AXE_CORE_CDN_URL


class FakePage:
    """Minimal async Playwright Page stub for testing e2e helpers."""

    def __init__(
        self,
        *,
        has_axe: bool = False,
        violations: list[dict[str, Any]] | None = None,
        layout_report: dict[str, Any] | None = None,
    ) -> None:
        self.has_axe = has_axe
        self.violations = violations or []
        self.layout_report = layout_report or {
            "scrollWidth": 667,
            "innerWidth": 667,
            "clipped": [],
            "undersized": [],
        }
        self.calls: list[str] = []

    async def evaluate(self, script: str, arg: Any = None) -> Any:
        _ = arg
        if "typeof window.axe" in script:
            self.calls.append("check_axe")
            return self.has_axe
        if "window.axe.run" in script:
            self.calls.append("run_axe")
            return json.dumps(self.violations)
        if "getAnimations" in script:
            self.calls.append("settle")
            return None
        if "scrollWidth" in script:
            self.calls.append("layout")
            return self.layout_report
        return None

    async def add_script_tag(self, *, url: str) -> None:
        assert url == AXE_CORE_CDN_URL
        self.calls.append("add_script")

    async def wait_for_function(self, script: str) -> None:
        if "window.axe" in script:
            self.calls.append("wait_axe")
        elif "q-table--grid" in script:
            self.calls.append("wait_grid")


@pytest.fixture
def fake_page_cls() -> type[FakePage]:
    """Return the FakePage stub class."""
    return FakePage
