"""Pure reconciliation planning from consistency findings.

Plans classify safe operator/caller decisions; this module never mutates stores,
starts tasks, or retries external work.
"""
from dataclasses import dataclass
from .cycle_consistency import inspect_cycle_consistency


@dataclass(frozen=True)
class ReconciliationAction:
    issue_code: str
    task_id: str
    action: str
    requires_human_review: bool
    rationale: str


@dataclass(frozen=True)
class ReconciliationPlan:
    consistent: bool
    actions: tuple
    unresolved: tuple


_ACTIONS = {
    "STATE_TASK_NOT_IN_SCHEDULER": ("STOP_AND_INSPECT", True, "State task is absent from scheduler; reconstructing it may alter dependency or assignment history."),
    "SCHEDULER_TASK_NOT_IN_STATE": ("QUARANTINE_RECORD", True, "Scheduler task has no cycle state declaration; do not silently adopt it."),
    "DISPATCH_TASK_NOT_IN_STATE": ("QUARANTINE_RECORD", True, "Dispatch record lacks declared task provenance."),
    "RESULT_TASK_NOT_IN_STATE": ("QUARANTINE_RESULT", True, "Result lacks declared task provenance."),
    "RESULT_TASK_NOT_IN_SCHEDULER": ("STOP_AND_INSPECT", True, "Result and scheduler history disagree; external work cannot be inferred."),
    "RESULT_WITH_ACTIVE_TASK": ("STOP_AND_INSPECT", True, "Result exists while task remains active; investigate ordering before further actions."),
    "ASSIGNMENT_ID_MISMATCH": ("STOP_AND_INSPECT", True, "Assignment identity conflict blocks safe reconciliation."),
    "AGENT_ID_MISMATCH": ("STOP_AND_INSPECT", True, "Agent identity conflict blocks safe reconciliation."),
    "STATUS_MISMATCH": ("STOP_AND_INSPECT", True, "Terminal status divergence needs authoritative history."),
    "DUPLICATE_DISPATCH": ("QUARANTINE_DUPLICATE", True, "Duplicate dispatch history cannot be merged automatically."),
    "DUPLICATE_RESULTS": ("QUARANTINE_DUPLICATE", True, "Duplicate result records require provenance review."),
    "DUPLICATE_STATE_TASK": ("STOP_AND_INSPECT", True, "Duplicate task specification IDs violate cycle identity."),
    "MALFORMED_TASK_SPEC": ("STOP_AND_INSPECT", True, "Malformed task spec prevents trustworthy reconstruction."),
    "INVALID_TASK_SPECS": ("STOP_AND_INSPECT", True, "Invalid task-spec collection prevents trustworthy reconstruction."),
    "INVALID_DISPATCH_LIST": ("STOP_AND_INSPECT", True, "Invalid dispatch collection prevents trustworthy reconstruction."),
    "MALFORMED_DISPATCH_IDENTITY": ("QUARANTINE_RECORD", True, "Dispatch identity fields are invalid and require review."),\n    "INVALID_SCHEDULER_TASK_ID": ("STOP_AND_INSPECT", True, "Scheduler task identity is invalid."),\n    "INVALID_SCHEDULER_STATUS": ("STOP_AND_INSPECT", True, "Scheduler status is missing or outside the declared vocabulary."),\n    "MALFORMED_DISPATCH": ("QUARANTINE_RECORD", True, "Malformed dispatch record is preserved for review."),
    "MALFORMED_SCHEDULER_RECORD": ("STOP_AND_INSPECT", True, "Malformed scheduler record prevents identity checks."),
    "INVALID_RESULTS": ("STOP_AND_INSPECT", True, "Invalid result collection prevents trustworthy reconciliation."),
    "MALFORMED_RESULT": ("QUARANTINE_RESULT", True, "Malformed result is preserved for review."),
}


def plan_reconciliation(state_snapshot, scheduler_snapshot):
    """Return a conservative, read-only action classification."""
    report = inspect_cycle_consistency(state_snapshot, scheduler_snapshot)
    actions = []
    unresolved = []
    for issue in report.issues:
        action = _ACTIONS.get(issue.code)
        if action is None:
            action = ("STOP_AND_INSPECT", True, "Issue code has no explicit safe reconciliation policy.")
        name, review, rationale = action
        actions.append(ReconciliationAction(issue.code, issue.task_id, name, review, rationale))
        unresolved.append(issue)
    return ReconciliationPlan(report.consistent, tuple(actions), tuple(unresolved))
