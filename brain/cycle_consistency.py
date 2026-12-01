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
    if not isinstance(state, dict):
        raise TypeError("snapshot state must be dict")
    issues = []
    specs = state.get("task_specs", [])
    if not isinstance(specs, list):
        issues.append(ConsistencyIssue("INVALID_TASK_SPECS", "", "task_specs must be a list")); specs = []
    spec_ids = set()
    for item in specs:
        if not isinstance(item, dict) or not isinstance(item.get("task_id"), str) or not item.get("task_id").strip():
            issues.append(ConsistencyIssue("MALFORMED_TASK_SPEC", "", "malformed task specification")); continue
        tid=item["task_id"]
        if tid in spec_ids: issues.append(ConsistencyIssue("DUPLICATE_STATE_TASK",tid,"duplicate task ID in cycle state"))
        spec_ids.add(tid)
    dispatch=state.get("dispatch_assignments",[])
    if not isinstance(dispatch,list):
        issues.append(ConsistencyIssue("INVALID_DISPATCH_LIST","","dispatch_assignments must be list")); dispatch=[]
    dispatch_by_task={}
    for item in dispatch:
        if not isinstance(item,dict) or not isinstance(item.get("task_id"),str) or not item.get("task_id").strip():
            issues.append(ConsistencyIssue("MALFORMED_DISPATCH","","malformed dispatch record")); continue
        tid=item["task_id"]
        if not isinstance(item.get("assignment_id"),str) or not item.get("assignment_id").strip() or not isinstance(item.get("agent_id"),str) or not item.get("agent_id").strip():
            issues.append(ConsistencyIssue("MALFORMED_DISPATCH_IDENTITY",tid,"dispatch assignment or agent ID missing"))
        if tid not in spec_ids: issues.append(ConsistencyIssue("DISPATCH_TASK_NOT_IN_STATE",tid,"dispatch record has no declared task spec"))
        if tid in dispatch_by_task: issues.append(ConsistencyIssue("DUPLICATE_DISPATCH",tid,"multiple dispatch records"))
        dispatch_by_task[tid]=item
    invalid_keys=[k for k in scheduler_snapshot if not isinstance(k,str) or not k.strip()]
    for k in invalid_keys: issues.append(ConsistencyIssue("INVALID_SCHEDULER_TASK_ID","","scheduler task IDs must be non-empty strings"))
    valid_ids={k for k in scheduler_snapshot if isinstance(k,str) and k.strip()}
    for tid in sorted(valid_ids-spec_ids): issues.append(ConsistencyIssue("SCHEDULER_TASK_NOT_IN_STATE",tid,"scheduler contains task absent from cycle state"))
    for tid in sorted(spec_ids-valid_ids): issues.append(ConsistencyIssue("STATE_TASK_NOT_IN_SCHEDULER",tid,"cycle state task absent from scheduler"))
    allowed={"QUEUED","ASSIGNED","RUNNING","SUCCEEDED","FAILED","BLOCKED","CANCELLED"}
    for tid,record in scheduler_snapshot.items():
        label=tid if isinstance(tid,str) else ""
        if not isinstance(record,dict):
            issues.append(ConsistencyIssue("MALFORMED_SCHEDULER_RECORD",label,"scheduler record must be a dict")); continue
        if record.get("status") not in allowed: issues.append(ConsistencyIssue("INVALID_SCHEDULER_STATUS",label,"scheduler status is missing or unknown"))
        d=dispatch_by_task.get(tid)
        if d is None:
            issues.append(ConsistencyIssue("MISSING_DISPATCH_RECORD",label,"scheduler task has no cycle dispatch record")); continue
        if record.get("assignment_id")!=d.get("assignment_id"): issues.append(ConsistencyIssue("ASSIGNMENT_ID_MISMATCH",label,"assignment IDs differ"))
        if record.get("agent_id")!=d.get("agent_id"): issues.append(ConsistencyIssue("AGENT_ID_MISMATCH",label,"agent IDs differ"))
        ss,ds=record.get("status"),d.get("status")
        if ss!=ds and ss not in {"ASSIGNED","RUNNING"}: issues.append(ConsistencyIssue("STATUS_MISMATCH",label,"terminal scheduler and dispatch status differ"))
    results=state.get("agent_results",[])
    if not isinstance(results,list):
        issues.append(ConsistencyIssue("INVALID_RESULTS","","agent_results must be list")); results=[]
    result_tasks=[]
    for result in results:
        if not isinstance(result,dict) or not isinstance(result.get("task_id"),str) or not result.get("task_id").strip():
            issues.append(ConsistencyIssue("MALFORMED_RESULT","","malformed ingested result")); continue
        tid=result["task_id"]; result_tasks.append(tid)
        if tid not in spec_ids: issues.append(ConsistencyIssue("RESULT_TASK_NOT_IN_STATE",tid,"result has no declared task spec"))
        if tid not in valid_ids: issues.append(ConsistencyIssue("RESULT_TASK_NOT_IN_SCHEDULER",tid,"result task absent from scheduler"))
        else:
            rec=scheduler_snapshot[tid]; status=rec.get("status") if isinstance(rec,dict) else None
            if status in {"ASSIGNED","RUNNING","QUEUED"}: issues.append(ConsistencyIssue("RESULT_WITH_ACTIVE_TASK",tid,"ingested result exists but scheduler task is not terminal"))
    if len(result_tasks)!=len(set(result_tasks)): issues.append(ConsistencyIssue("DUPLICATE_RESULTS","","duplicate ingested task results"))
    return ConsistencyReport(not issues,tuple(issues))
