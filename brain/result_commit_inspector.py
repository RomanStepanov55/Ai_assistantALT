"""Read-only result commit consistency inspection.

This inspects the two currently separate result-ingestion side effects: cycle-state
result receipt and scheduler terminal status. It deliberately does not repair or
retry either side.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class ResultCommitIssue:
    task_id: str
    code: str
    detail: str
    action: str


@dataclass(frozen=True)
class ResultCommitInspection:
    consistent: bool
    issues: tuple


_TERMINAL = {"SUCCEEDED", "FAILED"}


def inspect_result_commit(state_snapshot, scheduler_snapshot):
    if not hasattr(state_snapshot, "checkpoint") or not isinstance(scheduler_snapshot, dict):
        raise TypeError("expected StateSnapshot and scheduler snapshot dict")
    state = state_snapshot.checkpoint.state
    if not isinstance(state, dict):
        raise TypeError("state snapshot payload must be dict")
    receipts = state.get("agent_results", [])
    if not isinstance(receipts, list):
        return ResultCommitInspection(False, (ResultCommitIssue("", "INVALID_RECEIPTS",
            "agent_results is not a list", "STOP_AND_INSPECT"),))
    by_task = {}
    issues = []
    for item in receipts:
        if not isinstance(item, dict) or not isinstance(item.get("task_id"), str) or not item.get("task_id").strip():
            issues.append(ResultCommitIssue("", "MALFORMED_RECEIPT", "result receipt malformed", "STOP_AND_INSPECT"))
            continue
        tid=item["task_id"]
        if tid in by_task:
            issues.append(ResultCommitIssue(tid,"DUPLICATE_RECEIPT","multiple receipts for one task","STOP_AND_INSPECT"))
        by_task[tid]=item
    for tid,receipt in by_task.items():
        record=scheduler_snapshot.get(tid)
        if record is None:
            issues.append(ResultCommitIssue(tid,"RECEIPT_WITHOUT_SCHEDULER","receipt has no scheduler record","STOP_AND_INSPECT"))
            continue
        if not isinstance(record,dict):
            issues.append(ResultCommitIssue(tid,"MALFORMED_SCHEDULER","scheduler record malformed","STOP_AND_INSPECT"))
            continue
        status=record.get("status")
        if status not in _TERMINAL:
            issues.append(ResultCommitIssue(tid,"RECEIPT_WITH_NONTERMINAL_TASK",
                "state receipt exists but scheduler outcome is not terminal","RECONCILE_WITH_REVIEW"))
        expected="SUCCEEDED" if str(receipt.get("status","")).casefold() in {"ok","success","completed"} else "FAILED"
        if status in _TERMINAL and status!=expected:
            issues.append(ResultCommitIssue(tid,"RESULT_STATUS_DIVERGENCE",
                "scheduler terminal outcome differs from receipt-derived execution outcome","STOP_AND_INSPECT"))
    for tid,record in scheduler_snapshot.items():
        if not isinstance(tid,str) or not tid.strip() or not isinstance(record,dict):
            continue
        if record.get("status") in _TERMINAL and tid not in by_task:
            issues.append(ResultCommitIssue(tid,"TERMINAL_WITHOUT_RECEIPT",
                "scheduler terminal outcome has no cycle result receipt","RECONCILE_WITH_REVIEW"))
    return ResultCommitInspection(not issues,tuple(issues))
