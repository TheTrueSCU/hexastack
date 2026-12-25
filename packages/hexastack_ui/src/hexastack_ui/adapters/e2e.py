"""Reusable Playwright UI settle, responsive grid, and WCAG 2.1 AA audit helpers.

Notes/Architectural Intent:
    Centralizes deterministic animation settling, mobile grid-mode verification
    (ensuring Quasar has torn down desktop ``tbody tr td`` rows before geometry
    checks on ``.hq-responsive-table``), and axe-core scanning for downstream
    NiceGUI/Playwright E2E test suites without requiring Playwright at runtime.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

AXE_CORE_CDN_URL = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"


async def run_axe_scan(page: Any) -> list[dict[str, Any]]:
    """Inject axe-core and execute a WCAG 2.1 AA audit against the current page.

    Args:
        page: Active Playwright ``Page`` instance.

    Returns:
        List of axe-core violation dictionaries.

    Notes/Architectural Intent:
        Loads axe-core once per page from CDN and runs WCAG 2.1 A/AA tags.
    """
    has_axe = await page.evaluate("() => typeof window.axe !== 'undefined'")
    if not has_axe:
        await page.add_script_tag(url=AXE_CORE_CDN_URL)
        await page.wait_for_function("() => typeof window.axe !== 'undefined'")

    results_json = await page.evaluate(
        """async () => {
            const res = await window.axe.run(document, {
                runOnly: {
                    type: 'tag',
                    values: ['wcag2a', 'wcag2aa', 'wcag21aa']
                },
                rules: {
                    'aria-progressbar-name': { enabled: false }
                }
            });
            return JSON.stringify(res.violations || []);
        }"""
    )
    return json.loads(results_json)


async def wait_for_ui_settle(page: Any, selector: str | None = None) -> None:
    """Wait deterministically for active Web/CSS animations and layout rects to settle.

    Args:
        page: Active Playwright ``Page`` instance.
        selector: Optional CSS selector whose last matching element must hold a
            stable bounding rect across consecutive animation frames.

    Notes/Architectural Intent:
        Replaces fixed ``asyncio.sleep`` delays with animation-frame settling.
    """
    await page.evaluate(
        """async (sel) => {
            const deadline = performance.now() + 3000;
            const nextFrame = () => new Promise((r) => requestAnimationFrame(() => r()));
            while (performance.now() < deadline) {
                const running = document.getAnimations({ subtree: true }).filter(
                    (a) => a.playState === 'running' && a.effect && a.effect.getComputedTiming().iterations !== Infinity
                );
                if (running.length === 0) break;
                await Promise.race([
                    Promise.allSettled(running.map((a) => a.finished)),
                    new Promise((r) => setTimeout(r, 150)),
                ]);
                await nextFrame();
            }
            await nextFrame();
            if (sel) {
                const el = Array.from(document.querySelectorAll(sel)).at(-1);
                if (el) {
                    let prev = el.getBoundingClientRect();
                    for (let i = 0; i < 12; i++) {
                        await nextFrame();
                        const cur = el.getBoundingClientRect();
                        if (
                            Math.abs(cur.x - prev.x) < 0.5 &&
                            Math.abs(cur.y - prev.y) < 0.5 &&
                            Math.abs(cur.width - prev.width) < 0.5 &&
                            Math.abs(cur.height - prev.height) < 0.5
                        ) {
                            break;
                        }
                        prev = cur;
                    }
                }
            }
        }""",
        selector,
    )


async def wait_for_responsive_grid_mode(page: Any) -> None:
    """Wait until all visible ``.hq-responsive-table`` elements are in mobile grid mode.

    Args:
        page: Active Playwright ``Page`` instance on a ``< 768px`` viewport.

    Notes/Architectural Intent:
        Prevents transient geometry/clipping assertions during the frame where
        Quasar switches from a wide ``tbody tr td`` table to ``.q-table--grid``
        cards on narrow viewports.
    """
    await page.wait_for_function(
        """() => {
            const tables = document.querySelectorAll('.hq-responsive-table');
            return Array.from(tables).every((t) => {
                const style = window.getComputedStyle(t);
                if (style.display === 'none' || style.visibility === 'hidden') return true;
                return t.classList.contains('q-table--grid') && !t.querySelector('tbody tr td');
            });
        }"""
    )


async def assert_layout_geometry_invariants(
    page: Any, view_name: str, viewport_width: int
) -> None:
    """Assert zero horizontal overflow, zero clipped controls, and WCAG 2.5.8 target size.

    Args:
        page: Active Playwright ``Page`` instance.
        view_name: Human-readable label included in assertion diagnostics.
        viewport_width: Active viewport width in CSS pixels.

    Raises:
        AssertionError: If horizontal overflow, clipped controls, or undersized
            (< 24x24px) interactive controls are detected.

    Notes/Architectural Intent:
        Settles UI animations first, then waits for responsive grid mode on
        narrow viewports (``< 768px``) and re-settles before measuring DOM rects.
    """
    await wait_for_ui_settle(page)
    if viewport_width < 768:
        await wait_for_responsive_grid_mode(page)
        await wait_for_ui_settle(page)
    report = await page.evaluate(
        """(vpWidth) => {
            const scrollWidth = document.documentElement.scrollWidth;
            const innerWidth = window.innerWidth;
            const clipped = [];
            const undersized = [];
            const controls = document.querySelectorAll('button, [role="button"]');
            for (const el of controls) {
                if (el.getAttribute('aria-hidden') === 'true') continue;
                const style = window.getComputedStyle(el);
                if (style.display === 'none' || style.visibility === 'hidden') continue;
                const r = el.getBoundingClientRect();
                if (r.width === 0 || r.height === 0) continue;
                if (r.left < -1 || r.right > vpWidth + 1) {
                    clipped.push({
                        label: (el.getAttribute('aria-label') || el.textContent || '').trim().slice(0, 40),
                        left: r.left,
                        right: r.right,
                    });
                }
                if (r.width < 24 || r.height < 24) {
                    undersized.push({
                        label: (el.getAttribute('aria-label') || el.textContent || '').trim().slice(0, 40),
                        width: r.width,
                        height: r.height,
                    });
                }
            }
            return { scrollWidth, innerWidth, clipped, undersized };
        }""",
        viewport_width,
    )
    scroll_width = int(report["scrollWidth"])
    inner_width = int(report["innerWidth"])
    if scroll_width > inner_width:
        msg = (
            f"Horizontal page overflow on {view_name}: "
            f"scrollWidth={scroll_width} > innerWidth={inner_width}"
        )
        raise AssertionError(msg)
    if report["clipped"] != []:
        msg = (
            f"Controls clipped outside {viewport_width}px on {view_name}: "
            f"{report['clipped']}"
        )
        raise AssertionError(msg)
    if report["undersized"] != []:
        msg = (
            f"Interactive controls below 24x24px WCAG 2.5.8 target size on "
            f"{view_name}: {report['undersized']}"
        )
        raise AssertionError(msg)


async def assert_wcag_and_layout(
    page: Any, view_name: str, viewport_width: int
) -> None:
    """Run DOM layout geometry invariants and axe-core WCAG 2.1 AA audit.

    Args:
        page: Active Playwright ``Page`` instance.
        view_name: Human-readable label included in assertion diagnostics.
        viewport_width: Active viewport width in CSS pixels.

    Raises:
        AssertionError: If layout geometry or critical/serious WCAG checks fail.

    Notes/Architectural Intent:
        Combines layout geometry and axe-core accessibility verification in one helper.
    """
    await assert_layout_geometry_invariants(page, view_name, viewport_width)
    violations = await run_axe_scan(page)
    critical = [v for v in violations if v.get("impact") in ("critical", "serious")]
    if critical:
        msg = f"Accessibility violations on {view_name}: {critical}"
        raise AssertionError(msg)


def switch_view_and_wait(
    switch_target: Any,
    ready_locator: Any,
    *,
    narrator: Any | None = None,
    caption: str | None = None,
    click_fn: Callable[[Any], Any] | None = None,
    expect_fn: Callable[[Any], Any] | None = None,
    timeout_ms: int = 20000,
) -> None:
    """Click a view-switcher control and wait reliably for its target element.

    Retries the click once if a background websocket re-render (e.g. NiceGUI)
    swallows the initial click before the panel swaps.

    Args:
        switch_target: Playwright ``Locator`` for the tab, button, or link that
            triggers the view switch.
        ready_locator: Playwright ``Locator`` expected to become visible once
            the target view has mounted.
        narrator: Optional ``WebNarrator`` / ``SplitViewNarrator`` used to click
            with narration and optional ``caption``.
        caption: Optional narration caption passed to ``narrator.click``.
        click_fn: Optional custom click callable (e.g.
            ``lambda loc: smart_click(page, loc)``). Takes precedence over
            ``narrator`` when both are provided.
        expect_fn: Optional Playwright ``expect`` callable. Lazily imports
            ``playwright.sync_api.expect`` when omitted.
        timeout_ms: Maximum wait time in milliseconds for ``ready_locator`` on
            the retry attempt (the initial attempt waits half, minimum 3000 ms).

    Raises:
        AssertionError: If ``ready_locator`` does not become visible after the
            initial click and one retry.

    Notes/Architectural Intent:
        Generalized from NiceGUI dashboard E2E tests so both raw Playwright
        tests (via ``click_fn`` or direct ``.click()``) and narrated demos
        (via ``narrator``) share the same retry-on-rerender contract without
        requiring Playwright at module import time.
    """
    if expect_fn is None:
        from playwright.sync_api import expect as expect_fn

    if click_fn is not None:
        click_fn(switch_target)
    elif narrator is not None:
        if caption is not None:
            narrator.click(switch_target, caption=caption)
        else:
            narrator.click(switch_target)
    else:
        switch_target.click()

    half_timeout = max(timeout_ms // 2, 3000)
    try:
        expect_fn(ready_locator).to_be_visible(timeout=half_timeout)
    except AssertionError:
        # Retry once in case a background refresh swapped the element mid-click.
        switch_target.click()
        expect_fn(ready_locator).to_be_visible(timeout=timeout_ms)


__all__ = [
    "assert_layout_geometry_invariants",
    "assert_wcag_and_layout",
    "AXE_CORE_CDN_URL",
    "run_axe_scan",
    "switch_view_and_wait",
    "wait_for_responsive_grid_mode",
    "wait_for_ui_settle",
]
