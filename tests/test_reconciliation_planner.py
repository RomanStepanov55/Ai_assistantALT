from types import SimpleNamespace
from brain.reconciliation_planner import plan_reconciliation


def snap(state):
    return SimpleNamespace(checkpoint=SimpleNamespace(state=state))


def test_consistent_cycle_has_no_actions():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[
        {"task_id":"t","assignment_id":"a","agent_id":"x","status":"ASSIGNED"}]}
    scheduler={"t":{"assignment_id":"a","agent_id":"x","status":"ASSIGNED"}}
    plan=plan_reconciliation(snap(state),scheduler)
    assert plan.consistent and plan.actions == () and plan.unresolved == ()


def test_conflicts_are_review_only_and_never_automatic():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[
        {"task_id":"t","assignment_id":"a","agent_id":"x","status":"ASSIGNED"}],
        "agent_results":[{"task_id":"t"}]}
    scheduler={"t":{"assignment_id":"wrong","agent_id":"x","status":"RUNNING"}}
    plan=plan_reconciliation(snap(state),scheduler)
    assert not plan.consistent
    assert plan.actions
    assert all(a.requires_human_review for a in plan.actions)
    assert all(a.action in {"STOP_AND_INSPECT","QUARANTINE_RECORD","QUARANTINE_RESULT",
                            "QUARANTINE_DUPLICATE"} for a in plan.actions)
