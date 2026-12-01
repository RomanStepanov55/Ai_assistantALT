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
        {"task_id":"t","assignment_id":"b","agent_id":"y","status":"ASSIGNED"}],"agent_results":[{"task_id":"t"},{"task_id":"t"}]}
    scheduler={"t":{"assignment_id":"wrong","agent_id":"x","status":"SUCCEEDED"},"extra":{"status":"QUEUED"}}
    codes={i.code for i in inspect_cycle_consistency(snapshot(state),scheduler).issues}
    assert {"DUPLICATE_DISPATCH","ASSIGNMENT_ID_MISMATCH","SCHEDULER_TASK_NOT_IN_STATE","DUPLICATE_RESULTS"}<=codes


def test_orphan_dispatch_and_result_are_reported():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[{"task_id":"orphan","assignment_id":"a","agent_id":"x","status":"ASSIGNED"}],"agent_results":[{"task_id":"orphan"}]}
    codes={i.code for i in inspect_cycle_consistency(snapshot(state),{"t":{"status":"QUEUED"}}).issues}
    assert {"DISPATCH_TASK_NOT_IN_STATE","RESULT_TASK_NOT_IN_STATE","RESULT_TASK_NOT_IN_SCHEDULER"}<=codes


def test_result_with_active_scheduler_is_reported():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[{"task_id":"t","assignment_id":"a","agent_id":"x","status":"RUNNING"}],"agent_results":[{"task_id":"t"}]}
    assert "RESULT_WITH_ACTIVE_TASK" in {i.code for i in inspect_cycle_consistency(snapshot(state),{"t":{"assignment_id":"a","agent_id":"x","status":"RUNNING"}}).issues}


def test_malformed_scheduler_record_is_reported():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[{"task_id":"t","assignment_id":"a","agent_id":"x","status":"ASSIGNED"}]}
    assert "MALFORMED_SCHEDULER_RECORD" in {i.code for i in inspect_cycle_consistency(snapshot(state),{"t":None}).issues}


def test_invalid_status_and_dispatch_identity_are_reported():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[{"task_id":"t","assignment_id":"","agent_id":"x","status":"ASSIGNED"}]}
    codes={i.code for i in inspect_cycle_consistency(snapshot(state),{"t":{"assignment_id":"","agent_id":"x","status":"UNKNOWN"}}).issues}
    assert {"MALFORMED_DISPATCH_IDENTITY","INVALID_SCHEDULER_STATUS"}<=codes


def test_empty_or_nonstring_task_ids_fail_closed():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[]}
    assert "INVALID_SCHEDULER_TASK_ID" in {i.code for i in inspect_cycle_consistency(snapshot(state),{"":{},1:{}}).issues}
