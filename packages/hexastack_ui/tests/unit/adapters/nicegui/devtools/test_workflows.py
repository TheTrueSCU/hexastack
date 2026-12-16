"""Unit tests for NiceGUI DevTools workflow DAG visualizer and simulator."""

from datetime import UTC, datetime
from unittest.mock import MagicMock

import hexaflow
import pytest
from nicegui import Client, ui
from nicegui.page import page
from rodi import Container

from hexastack_flow.domain.models import WorkflowExecutionResult
from hexastack_flow.ports.orchestrator import CqrsWorkflowOrchestratorPort
from hexastack_ui.adapters.nicegui.devtools.workflows import (
    _build_demo_workflow,
    _execute_saga_simulation,
    _render_workflow_mermaid,
    _render_workflow_tab,
    _resolve_available_workflows,
    _run_sync_safe,
)


def test_render_workflow_tab_success():
    """Verify _render_workflow_tab renders DAG visualizer and saga simulator."""
    client = Client(page("/test-workflow-tab"))
    with client.layout.default_slot:
        container = Container()
        _render_workflow_tab(container)

    sim_btns = [
        e
        for e in client.elements.values()
        if isinstance(e, ui.button) and e._props.get("label") == "Simulate Saga"
    ]
    assert len(sim_btns) == 1
    listener = list(sim_btns[0]._event_listeners.values())[0]
    handler = listener.handler
    assert callable(handler)
    handler(None)


def test_render_workflow_tab_with_orchestrator():
    """Verify _render_workflow_tab when CqrsWorkflowOrchestratorPort is present."""
    mock_orch = MagicMock(spec=CqrsWorkflowOrchestratorPort)
    mock_orch.render.return_value = "flowchart TD\n  step1-->step2"
    now = datetime.now(UTC)
    mock_orch.simulate.return_value = WorkflowExecutionResult(
        run_id="run-sim-1",
        workflow_name="order_saga",
        status="COMPLETED",
        completed_steps=("validate_order", "authorize_payment", "dispatch_order"),
        outputs={},
        started_at=now,
        ended_at=now,
    )

    container = Container()
    container.add_instance(mock_orch, declared_class=CqrsWorkflowOrchestratorPort)

    client = Client(page("/test-workflow-tab-orch"))
    with client.layout.default_slot:
        _render_workflow_tab(container)

    sim_btns = [
        e
        for e in client.elements.values()
        if isinstance(e, ui.button) and e._props.get("label") == "Simulate Saga"
    ]
    assert len(sim_btns) == 1
    listener = list(sim_btns[0]._event_listeners.values())[0]
    handler = listener.handler
    assert callable(handler)
    handler(None)
    mock_orch.simulate.assert_called_once()


def test_render_workflow_tab_missing_hexaflow(monkeypatch):
    """Verify _render_workflow_tab renders fallback notice when hexaflow is absent."""
    monkeypatch.setattr(
        "hexastack_ui.adapters.nicegui.devtools.workflows.optional_dependency",
        lambda name: None,
    )

    client = Client(page("/test-workflow-tab-missing"))
    with client.layout.default_slot:
        container = Container()
        _render_workflow_tab(container)


def test_workflow_visual_controls_and_helpers():
    """Verify workflow DevTools visual controls, direction toggle, and helpers."""
    demo_wf = _build_demo_workflow(hexaflow)
    assert getattr(demo_wf, "name", "") == "order_saga"

    container = Container()
    resolved = _resolve_available_workflows(container, None, hexaflow)
    assert "order_saga (Demo)" in resolved

    diagram_td = _render_workflow_mermaid(
        None, demo_wf, direction="TD", highlight_cp=False
    )
    assert isinstance(diagram_td, str)

    diagram_lr = _render_workflow_mermaid(
        None,
        demo_wf,
        direction="LR",
        highlight_cp=True,
        highlight_nodes={"validate_order"},
    )
    assert isinstance(diagram_lr, str)

    mock_log = MagicMock()
    completed = _execute_saga_simulation(None, demo_wf, mock_log)
    assert len(completed) == 3

    none_res = _render_workflow_mermaid(None, None)
    assert "No workflow diagram available" in none_res

    empty_completed = _execute_saga_simulation(None, None, mock_log)
    assert len(empty_completed) == 0

    client = Client(page("/test-workflow-controls"))
    with client.layout.default_slot:
        _render_workflow_tab(container)

    reset_btns = [
        e
        for e in client.elements.values()
        if isinstance(e, ui.button) and e._props.get("label") == "Reset Highlights"
    ]
    assert len(reset_btns) == 1
    reset_listener = list(reset_btns[0]._event_listeners.values())[0]
    reset_handler = reset_listener.handler
    assert callable(reset_handler)
    if callable(reset_handler):
        reset_handler(None)

    dir_selects = [
        e
        for e in client.elements.values()
        if isinstance(e, ui.select) and e._props.get("label") == "Layout Direction"
    ]
    assert len(dir_selects) == 1
    dir_selects[0].set_value("LR")

    cp_switches = [
        e
        for e in client.elements.values()
        if isinstance(e, ui.switch) and getattr(e, "text", "") == "Critical Path"
    ]
    assert len(cp_switches) == 1
    cp_switches[0].set_value(True)


@pytest.mark.anyio
async def test_simulation_branches_and_sync_safe():
    """Verify simulation non-completed status, failure logging, and sync safe worker."""
    mock_orch = MagicMock()
    mock_orch.simulate.return_value = MagicMock(
        status="FAILED", completed_steps=["step_fail"], outputs={"error": "aborted"}
    )
    log_output = MagicMock()
    wf_mock = MagicMock()
    wf_mock.name = "failing_workflow"

    completed = _execute_saga_simulation(mock_orch, wf_mock, log_output)
    assert completed == ["step_fail"]
    assert any("⚠️ [WARNING]" in call[0][0] for call in log_output.push.call_args_list)

    mock_orch_err = MagicMock()
    mock_orch_err.simulate.side_effect = RuntimeError("Simulation engine crashed")
    log_output.reset_mock()
    completed_err = _execute_saga_simulation(mock_orch_err, wf_mock, log_output)
    assert completed_err == []
    assert any("❌ [ERROR]" in call[0][0] for call in log_output.push.call_args_list)

    def simple_sync_add(a: int, b: int) -> int:
        return a + b

    result = _run_sync_safe(simple_sync_add, 10, 20)
    assert result == 30
