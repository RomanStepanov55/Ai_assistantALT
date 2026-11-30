from types import SimpleNamespace
from brain.cycle_consistency import inspect_cycle_consistency


def snapshot(state):
    return SimpleNamespace(checkpoint=SimpleNamespace(state=state))


def test_consistency_clean():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[{"task_id":"t","assignment_id":"a","agent_id":"x","status":"ASSIGNED"}]}
    scheduler={"t":{"assignment_id":"a","agent_id":"x","status":"ASSIGNED"}}
    assert inspect_cycle_consistency(snapshot(state),scheduler).consistent


def test_consistency_reports_mismatch_and_duplicates():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[
        {"task_id":"t","assignment_id":"a","agent_id":"x","status":"ASSIGNED"},
        {"task_id":"t","assignment_id":"b","agent_id":"y","status":"ASSIGNED"}],
        "agent_results":[{"task_id":"t"},{"task_id":"t"}]}
    scheduler={"t":{"assignment_id":"wrong","agent_id":"x","status":"RUNNING"},"extra":{"status":"QUEUED"}}
    report=inspect_cycle_consistency(snapshot(state),scheduler)
    codes={i.code for i in report.issues}
    assert not report.consistent
    assert {"DUPLICATE_DISPATCH","ASSIGNMENT_ID_MISMATCH","SCHEDULER_TASK_NOT_IN_STATE","DUPLICATE_RESULTS"}<=codes
