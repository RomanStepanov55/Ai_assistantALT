from types import SimpleNamespace
from brain.cycle_integrity_audit import audit_cycle_integrity


def snap(state):
    return SimpleNamespace(checkpoint=SimpleNamespace(state=state))


def test_audit_clean_empty_cycle():
    report=audit_cycle_integrity(snap({"task_specs":[],"dispatch_assignments":[],"agent_results":[]}),{})
    assert report.consistent
    assert report.issue_count==0
    assert report.recommendation=="NO_REVIEW_REQUIRED"


def test_audit_combines_task_and_receipt_findings():
    state={"task_specs":[{"task_id":"t"}],"dispatch_assignments":[
        {"task_id":"t","assignment_id":"a","agent_id":"x","status":"RUNNING"}],
        "agent_results":[{"task_id":"t","agent_id":"x","status":"success"}]}
    scheduler={"t":{"assignment_id":"a","agent_id":"x","status":"RUNNING"}}
    report=audit_cycle_integrity(snap(state),scheduler)
    assert not report.consistent
    assert report.issue_count>=1
    assert report.recommendation=="STOP_AND_REVIEW"
    assert "RESULT_WITH_ACTIVE_TASK" in report.issue_codes
    assert "RECEIPT_WITH_NONTERMINAL_TASK" in report.issue_codes


def test_audit_does_not_mutate_inputs():
    state={"task_specs":[],"dispatch_assignments":[],"agent_results":[]}
    scheduler={}
    audit_cycle_integrity(snap(state),scheduler)
    assert state=={"task_specs":[],"dispatch_assignments":[],"agent_results":[]}
    assert scheduler=={}
