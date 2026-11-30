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
    if not hasattr(state_snapshot,"checkpoint") or not isinstance(scheduler_snapshot,dict):
        raise TypeError("expected StateSnapshot and scheduler snapshot dict")
    state=state_snapshot.checkpoint.state
    issues=[]
    specs=state.get("task_specs",[])
    if not isinstance(specs,list):
        issues.append(ConsistencyIssue("INVALID_TASK_SPECS","","task_specs must be a list"))
        specs=[]
    spec_ids=set()
    for item in specs:
        if not isinstance(item,dict) or not isinstance(item.get("task_id"),str):
            issues.append(ConsistencyIssue("MALFORMED_TASK_SPEC","","malformed task specification"))
            continue
        tid=item["task_id"]
        if tid in spec_ids:
            issues.append(ConsistencyIssue("DUPLICATE_STATE_TASK",tid,"duplicate task ID in cycle state"))
        spec_ids.add(tid)
    dispatch=state.get("dispatch_assignments",[])
    if not isinstance(dispatch,list):
        issues.append(ConsistencyIssue("INVALID_DISPATCH_LIST","","dispatch_assignments must be list"))
        dispatch=[]
    dispatch_by_task={}
    for item in dispatch:
        if not isinstance(item,dict) or not isinstance(item.get("task_id"),str):
            issues.append(ConsistencyIssue("MALFORMED_DISPATCH","","malformed dispatch record"))
            continue
        tid=item["task_id"]
        if tid in dispatch_by_task:
            issues.append(ConsistencyIssue("DUPLICATE_DISPATCH",tid,"multiple dispatch records"))
        dispatch_by_task[tid]=item
    for tid in sorted(set(scheduler_snapshot)-spec_ids):
        issues.append(ConsistencyIssue("SCHEDULER_TASK_NOT_IN_STATE",tid,"scheduler contains task absent from cycle state"))
    for tid in sorted(spec_ids-set(scheduler_snapshot)):
        issues.append(ConsistencyIssue("STATE_TASK_NOT_IN_SCHEDULER",tid,"cycle state task absent from scheduler"))
    for tid,record in scheduler_snapshot.items():
        if tid not in dispatch_by_task:
            issues.append(ConsistencyIssue("MISSING_DISPATCH_RECORD",tid,"scheduler task has no cycle dispatch record"))
            continue
        d=dispatch_by_task[tid]
        if record.get("assignment_id")!=d.get("assignment_id"):
            issues.append(ConsistencyIssue("ASSIGNMENT_ID_MISMATCH",tid,"assignment IDs differ"))
        if record.get("agent_id")!=d.get("agent_id"):
            issues.append(ConsistencyIssue("AGENT_ID_MISMATCH",tid,"agent IDs differ"))
        if record.get("status")!=d.get("status") and d.get("status") not in {"ASSIGNED","RUNNING"}:
            issues.append(ConsistencyIssue("STATUS_MISMATCH",tid,"scheduler and dispatch status differ"))
    result_tasks=[]
    results=state.get("agent_results",[])
    if not isinstance(results,list):
        issues.append(ConsistencyIssue("INVALID_RESULTS","","agent_results must be list"))
        results=[]
    for result in results:
        if isinstance(result,dict) and isinstance(result.get("task_id"),str):
            result_tasks.append(result["task_id"])
    if len(result_tasks)!=len(set(result_tasks)):
        issues.append(ConsistencyIssue("DUPLICATE_RESULTS","","duplicate ingested task results"))
    return ConsistencyReport(not issues,tuple(issues))
