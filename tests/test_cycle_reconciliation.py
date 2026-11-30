"""Tests for read-only cycle reconciliation composition."""
from brain.cycle_reconciliation import reconcile_cycle_snapshot


class Checkpoint:
    def __init__(self, state):
        self.state = state


class Snapshot:
    def __init__(self, state):
        self.checkpoint = Checkpoint(state)


def test_clean_snapshot_reports_no_reconciliation():
    state = Snapshot({"task_specs": [], "dispatch_assignments": [], "agent_results": []})
    report = reconcile_cycle_snapshot(state, {})
    assert report.consistent
    assert not report.inspection_required
    assert report.issue_count == 0
    assert report.recommendation == "NO_RECONCILIATION_REQUIRED"
    assert report.plan.consistent


def test_mismatch_requires_review_and_never_repairs():
    state = Snapshot({"task_specs": [{"task_id": "t1"}],
                      "dispatch_assignments": [], "agent_results": []})
    scheduler = {"t1": {"assignment_id": "a1", "agent_id": "agent", "status": "ASSIGNED"}}
    report = reconcile_cycle_snapshot(state, scheduler)
    assert not report.consistent
    assert report.inspection_required
    assert report.issue_count > 0
    assert report.recommendation == "STOP_AND_REVIEW_PLAN"
    assert report.plan.actions
    assert report.plan.unresolved
    assert state.checkpoint.state["task_specs"] == [{"task_id": "t1"}]
    assert scheduler["t1"]["status"] == "ASSIGNED"
