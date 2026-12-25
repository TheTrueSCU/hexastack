"""Playwright End-to-End browser tests and feature demo recording for Hexastack DevTools."""

import pytest
from hexaqual.adapters.testing import WebNarrator, smart_click
from playwright.sync_api import Page, expect

from hexastack_ui.adapters.e2e import switch_view_and_wait


@pytest.mark.e2e
def test_devtools_page_rendering_and_tabs(devtools_server: str, page: Page) -> None:
    """Verify DevTools header, tabs, and CQRS pipeline render properly in real browser."""
    page.goto(devtools_server)

    # 1. Check DevTools header
    expect(page.get_by_text("Hexastack DevTools")).to_be_visible()

    # 2. Check tab headers exist
    expect(page.get_by_text("CQRS Registry")).to_be_visible()
    expect(page.get_by_text("Workflows")).to_be_visible()
    expect(page.get_by_text("Feature Flags")).to_be_visible()
    expect(page.get_by_text("DI Container")).to_be_visible()
    expect(page.get_by_text("Resource Topology")).to_be_visible()

    # 3. Check middleware pipeline visualizer chips
    expect(page.get_by_text("CorrelationMiddleware")).to_be_visible()
    expect(page.get_by_text("TimingMiddleware")).to_be_visible()
    expect(page.get_by_text("LoggingMiddleware")).to_be_visible()
    expect(page.get_by_text("Handler Execution")).to_be_visible()

    # 4. Click Workflows tab
    switch_view_and_wait(
        page.get_by_text("Workflows"),
        page.get_by_text("Workflow Execution Graph (Mermaid)"),
        click_fn=lambda loc: smart_click(page, loc),
    )

    # 5. Click Feature Flags tab
    switch_view_and_wait(
        page.get_by_text("Feature Flags"),
        page.get_by_text("Active Feature Flags"),
        click_fn=lambda loc: smart_click(page, loc),
    )

    # 6. Click DI Container tab
    switch_view_and_wait(
        page.get_by_text("DI Container"),
        page.get_by_text("Dependency Injection Services"),
        click_fn=lambda loc: smart_click(page, loc),
    )

    # 7. Click Resource Topology tab
    switch_view_and_wait(
        page.get_by_text("Resource Topology"),
        page.get_by_text("Resource Interconnect Topology"),
        click_fn=lambda loc: smart_click(page, loc),
    )


@pytest.mark.e2e
@pytest.mark.demo
def test_devtools_interactive_ping_dispatcher(
    devtools_server: str, page: Page, demo: WebNarrator
) -> None:
    """Narrated feature demo: Inspect CQRS pipeline & live dispatch PingDemoCommand."""
    # --8<-- [start:devtools-ping-demo]
    demo.goto(devtools_server, caption="Welcome to Hexastack Interactive DevTools")

    # Step 1: Switch to CQRS Registry tab
    demo.click(
        page.get_by_text("CQRS Registry"),
        caption="Navigating to the CQRS Registry & Pipeline visualizer",
    )

    # Step 2: Locate and dispatch the ping demo command
    dispatch_button = page.get_by_role("button", name="Dispatch Ping Command")
    expect(dispatch_button).to_be_visible()

    demo.click(
        dispatch_button,
        caption="Dispatching PingDemoCommand through the middleware pipeline",
    )

    # Step 3: Verify execution result logged in DOM
    demo.step("Observing live handler response and execution logs")
    expect(page.get_by_text("➡️ [DISPATCH] PingDemoCommand")).to_be_visible(timeout=5000)
    expect(page.get_by_text("✅ [SUCCESS] Result: reply='PONG:")).to_be_visible(
        timeout=5000
    )
    demo.sync(1.5)
    # --8<-- [end:devtools-ping-demo]


@pytest.mark.e2e
@pytest.mark.demo
def test_devtools_workflow_saga_simulator(
    devtools_server: str, page: Page, demo: WebNarrator
) -> None:
    """Narrated feature demo: Explore workflow DAG and simulate dry-run saga execution."""
    # --8<-- [start:devtools-saga-demo]
    demo.goto(devtools_server, caption="Welcome to Hexastack Interactive DevTools")

    # Step 1: Switch to Workflows tab
    switch_view_and_wait(
        page.get_by_text("Workflows"),
        page.get_by_text("Workflow Execution Graph (Mermaid)"),
        narrator=demo,
        caption="Navigating to the Workflow Orchestration & DAG Visualizer panel",
    )

    # Step 2: Toggle layout direction
    demo.step("Adjusting graph layout direction to Left-to-Right (LR)")
    dir_selector = page.get_by_label("Layout Direction")
    if dir_selector.is_visible():
        demo.click(
            dir_selector, caption="Selecting Left-to-Right DAG layout orientation"
        )
        page.get_by_text("Left-to-Right (LR)").click()

    # Step 3: Toggle critical path switch
    cp_switch = page.get_by_text("Critical Path")
    if cp_switch.is_visible():
        demo.click(cp_switch, caption="Highlighting the critical path across stages")

    # Step 4: Click Simulate Saga button
    simulate_button = page.get_by_role("button", name="Simulate Saga")
    expect(simulate_button).to_be_visible()
    demo.click(
        simulate_button,
        caption="Executing fail-closed dry-run saga simulation with zero side effects",
    )

    # Step 5: Verify simulation status and step checkpoints logged in DOM
    demo.step("Observing step checkpoints and simulation log outputs")
    expect(page.get_by_text("Starting dry-run saga simulation")).to_be_visible(
        timeout=5000
    )
    expect(page.get_by_text("COMPLETED STEPS")).to_be_visible(timeout=5000)
    expect(page.get_by_text("Dry-run simulation completed safely")).to_be_visible(
        timeout=5000
    )
    demo.sync(1.5)

    # Step 6: Reset visual highlights
    reset_button = page.get_by_role("button", name="Reset Highlights")
    expect(reset_button).to_be_visible()
    demo.click(
        reset_button,
        caption="Resetting visual step highlights and clearing simulation state",
    )
    expect(page.get_by_text("Visual highlights cleared")).to_be_visible(timeout=5000)
    demo.sync(1.0)
    # --8<-- [end:devtools-saga-demo]
