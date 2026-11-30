from types import SimpleNamespace
from brain.cycle_consistency import inspect_cycle_consistency


def snapshot(state):
    return SimpleNamespace(checkpoint=SimpleNamespace(state=state))


def test_consistency_clean_and_active_status_lag_allowed():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[{"task_id":"t","assignment_id":"a","agent_id":"x","status":"ASSIGNED"}]}
    scheduler={"t":{"assignment_id":"a","agent_id":"x","status":"RUNNING"}}
    assert inspect_cycle_consistency(snapshot(state),scheduler).consistent


def test_consistency_reports_mismatch_and_duplicates():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[
        {"task_id":"t","assignment_id":"a","agent_id":"x","status":"ASSIGNED"},
        {"task_id":"t","assignment_id":"b","agent_id":"y","status":"ASSIGNED"}],
        "agent_results":[{"task_id":"t"},{"task_id":"t"}]}
    scheduler={"t":{"assignment_id":"wrong","agent_id":"x","status":"SUCCEEDED"},"extra":{"status":"QUEUED"}}
    report=inspect_cycle_consistency(snapshot(state),scheduler)
    codes={i.code for i in report.issues}
    assert not report.consistent
    assert {"DUPLICATE_DISPATCH","ASSIGNMENT_ID_MISMATCH","SCHEDULER_TASK_NOT_IN_STATE","DUPLICATE_RESULTS"}<=codes


def test_orphan_dispatch_and_result_are_reported():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[
        {"task_id":"orphan","assignment_id":"a","agent_id":"x","status":"ASSIGNED"}],
        "agent_results":[{"task_id":"orphan"}]}
    report=inspect_cycle_consistency(snapshot(state),{"t":{"status":"QUEUED"}})
    codes={i.code for i in report.issues}
    assert {"DISPATCH_TASK_NOT_IN_STATE","RESULT_TASK_NOT_IN_STATE","RESULT_TASK_NOT_IN_SCHEDULER"}<=codes


def test_result_with_active_scheduler_is_reported():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[
        {"task_id":"t","assignment_id":"a","agent_id":"x","status":"RUNNING"}],
        "agent_results":[{"task_id":"t"}]}
    report=inspect_cycle_consistency(snapshot(state),{"t":{"assignment_id":"a","agent_id":"x","status":"RUNNING"}})
    assert "RESULT_WITH_ACTIVE_TASK" in {i.code for i in report.issues}


def test_malformed_scheduler_record_is_reported():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[
        {"task_id":"t","assignment_id":"a","agent_id":"x","status":"ASSIGNED"}]}
    report=inspect_cycle_consistency(snapshot(state),{"t":None})
    assert "MALFORMED_SCHEDULER_RECORD" in {i.code for i in report.issues}
