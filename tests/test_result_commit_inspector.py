from types import SimpleNamespace
from brain.result_commit_inspector import inspect_result_commit


def snap(state):
    return SimpleNamespace(checkpoint=SimpleNamespace(state=state))


def test_matching_receipt_and_terminal_scheduler():
    report=inspect_result_commit(snap({"agent_results":[{"task_id":"t","status":"success"}]}),
                                 {"t":{"status":"SUCCEEDED"}})
    assert report.consistent


def test_receipt_without_terminal_scheduler_requires_review():
    report=inspect_result_commit(snap({"agent_results":[{"task_id":"t","status":"success"}]}),
                                 {"t":{"status":"RUNNING"}})
    assert not report.consistent
    assert report.issues[0].code=="RECEIPT_WITH_NONTERMINAL_TASK"


def test_terminal_scheduler_without_receipt_detected():
    report=inspect_result_commit(snap({"agent_results":[]}),{"t":{"status":"FAILED"}})
    assert report.issues[0].code=="TERMINAL_WITHOUT_RECEIPT"


def test_mismatched_terminal_outcomes_fail_closed():
    report=inspect_result_commit(snap({"agent_results":[{"task_id":"t","status":"success"}]}),
                                 {"t":{"status":"FAILED"}})
    assert report.issues[0].code=="RESULT_STATUS_DIVERGENCE"


def test_duplicate_receipts_detected():
    report=inspect_result_commit(snap({"agent_results":[{"task_id":"t","status":"success"},{"task_id":"t","status":"success"}]}),
                                 {"t":{"status":"SUCCEEDED"}})
    assert "DUPLICATE_RECEIPT" in {i.code for i in report.issues}
