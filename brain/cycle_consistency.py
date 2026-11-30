"""Read-only consistency diagnostics across cycle state and scheduler snapshots."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ConsistencyIssue:
    code: str
    task_id: str
    detail: str


@dataclass(frozen=True)
class ConsistencyReport:
    consistent: bool
    issues: tuple


def inspect_cycle_consistency(state_snapshot, scheduler_snapshot):
    """Diagnose mismatches; never mutate state or infer external-work completion."""
    if not hasattr(state_snapshot, "checkpoint") or not isinstance(scheduler_snapshot, dict):
        raise TypeError("expected StateSnapshot and scheduler snapshot dict")
    state = state_snapshot.checkpoint.state
    issues = []
    specs = state.get("task_specs", [])
    if not isinstance(specs, list):
        issues.append(ConsistencyIssue("INVALID_TASK_SPECS", "", "task_specs must be a list"))
        specs = []
    spec_ids = set()
    for item in specs:
        if not isinstance(item, dict) or not isinstance(item.get("task_id"), str) or not item.get("task_id"):
            issues.append(ConsistencyIssue("MALFORMED_TASK_SPEC", "", "malformed task specification"))
            continue
        tid = item["task_id"]
        if tid in spec_ids:
            issues.append(ConsistencyIssue("DUPLICATE_STATE_TASK", tid, "duplicate task ID in cycle state"))
        spec_ids.add(tid)

    dispatch = state.get("dispatch_assignments", [])
    if not isinstance(dispatch, list):
        issues.append(ConsistencyIssue("INVALID_DISPATCH_LIST", "", "dispatch_assignments must be list"))
        dispatch = []
    dispatch_by_task = {}
    for item in dispatch:
        if not isinstance(item, dict) or not isinstance(item.get("task_id"), str) or not item.get("task_id"):
            issues.append(ConsistencyIssue("MALFORMED_DISPATCH", "", "malformed dispatch record"))
            continue
        tid = item["task_id"]
        if tid not in spec_ids:
            issues.append(ConsistencyIssue("DISPATCH_TASK_NOT_IN_STATE", tid, "dispatch record has no declared task spec"))
        if tid in dispatch_by_task:
            issues.append(ConsistencyIssue("DUPLICATE_DISPATCH", tid, "multiple dispatch records"))
        dispatch_by_task[tid] = item

    for tid in sorted(set(scheduler_snapshot) - spec_ids):
        issues.append(ConsistencyIssue("SCHEDULER_TASK_NOT_IN_STATE", tid, "scheduler contains task absent from cycle state"))
    for tid in sorted(spec_ids - set(scheduler_snapshot)):
        issues.append(ConsistencyIssue("STATE_TASK_NOT_IN_SCHEDULER", tid, "cycle state task absent from scheduler"))
    for tid, record in scheduler_snapshot.items():
        if not isinstance(record, dict):
            issues.append(ConsistencyIssue("MALFORMED_SCHEDULER_RECORD", tid, "scheduler record must be a dict"))
            continue
        d = dispatch_by_task.get(tid)
        if d is None:
            issues.append(ConsistencyIssue("MISSING_DISPATCH_RECORD", tid, "scheduler task has no cycle dispatch record"))
            continue
        if record.get("assignment_id") != d.get("assignment_id"):
            issues.append(ConsistencyIssue("ASSIGNMENT_ID_MISMATCH", tid, "assignment IDs differ"))
        if record.get("agent_id") != d.get("agent_id"):
            issues.append(ConsistencyIssue("AGENT_ID_MISMATCH", tid, "agent IDs differ"))
        sched_status = record.get("status")
        dispatch_status = d.get("status")
        # Dispatch records may lag only across the active ASSIGNED/RUNNING boundary.
        # Terminal scheduler outcomes must be reflected explicitly to avoid silent divergence.
        if sched_status != dispatch_status and sched_status not in {"ASSIGNED", "RUNNING"}:
            issues.append(ConsistencyIssue("STATUS_MISMATCH", tid, "terminal scheduler and dispatch status differ"))

    results = state.get("agent_results", [])
    if not isinstance(results, list):
        issues.append(ConsistencyIssue("INVALID_RESULTS", "", "agent_results must be list"))
        results = []
    result_tasks = []
    for result in results:
        if not isinstance(result, dict) or not isinstance(result.get("task_id"), str):
            issues.append(ConsistencyIssue("MALFORMED_RESULT", "", "malformed ingested result"))
            continue
        tid = result["task_id"]
        result_tasks.append(tid)
        if tid not in spec_ids:
            issues.append(ConsistencyIssue("RESULT_TASK_NOT_IN_STATE", tid, "result has no declared task spec"))
        if tid not in scheduler_snapshot:
            issues.append(ConsistencyIssue("RESULT_TASK_NOT_IN_SCHEDULER", tid, "result task absent from scheduler"))
        else:
            status = scheduler_snapshot[tid].get("status") if isinstance(scheduler_snapshot[tid], dict) else None
            if status in {"ASSIGNED", "RUNNING", "QUEUED"}:
                issues.append(ConsistencyIssue("RESULT_WITH_ACTIVE_TASK", tid, "ingested result exists but scheduler task is not terminal"))
    if len(result_tasks) != len(set(result_tasks)):
        issues.append(ConsistencyIssue("DUPLICATE_RESULTS", "", "duplicate ingested task results"))
    return ConsistencyReport(not issues, tuple(issues))
