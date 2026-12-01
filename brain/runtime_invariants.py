"""Read-only system invariants for the integrated ACA 2.0 cycle runtime.

This module is a diagnostic, not an owner: it never mutates cycle state,
scheduler records, budget counters, evidence or the journal. It exists so tests
(and operators) can assert the cross-component invariants that individual
components cannot see on their own.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .budget_manager import BudgetManager
from .cognitive_state_manager import CognitiveStateManager
from .contracts import CycleStatus, EvidenceStatus
from .evidence_store import EvidenceStore
from .local_event_store import LocalEventStore
from .task_orchestrator import AgentScheduler, TaskStatus


@dataclass(frozen=True)
class InvariantIssue:
    code: str
    detail: str


@dataclass(frozen=True)
class InvariantReport:
    consistent: bool
    issues: tuple

    @property
    def codes(self) -> tuple:
        return tuple(issue.code for issue in self.issues)


_TERMINAL_TASKS = {"SUCCEEDED", "FAILED", "BLOCKED", "CANCELLED"}
_SUCCESS_RECEIPTS = {"ok", "success", "completed"}
_POST_EXECUTION = {CycleStatus.VERIFYING, CycleStatus.REFLECTING,
                   CycleStatus.COMPLETED, CycleStatus.FAILED, CycleStatus.CANCELLED}


def _dependency_issues(specs_by_id: dict) -> list:
    """Validate dependency identity and acyclicity independent of the scheduler."""
    issues = []
    declared = set(specs_by_id)
    for task_id, spec in specs_by_id.items():
        dependencies = spec.get("dependencies", [])
        if (not isinstance(dependencies, list)
                or any(not isinstance(dep, str) or not dep.strip() for dep in dependencies)):
            issues.append(InvariantIssue("INVALID_DEPENDENCIES",
                                         f"task {task_id} has malformed dependencies"))
            continue
        if len(set(dependencies)) != len(dependencies):
            issues.append(InvariantIssue("DUPLICATE_DEPENDENCY",
                                         f"task {task_id} repeats a dependency"))
        missing = sorted(set(dependencies) - declared)
        if missing:
            issues.append(InvariantIssue("UNKNOWN_DEPENDENCY",
                                         f"task {task_id} depends on undeclared tasks: {missing}"))
    visiting, visited = set(), set()

    def visit(task_id):
        if task_id in visiting:
            issues.append(InvariantIssue("DEPENDENCY_CYCLE",
                                         f"dependency cycle passes through {task_id}"))
            return
        if task_id in visited or task_id not in specs_by_id:
            return
        visiting.add(task_id)
        dependencies = specs_by_id[task_id].get("dependencies", [])
        if isinstance(dependencies, list):
            for dependency in dependencies:
                visit(dependency)
        visiting.discard(task_id)
        visited.add(task_id)

    for task_id in specs_by_id:
        visit(task_id)
    return issues


def check_invariants(*, state: CognitiveStateManager,
                     scheduler: Optional[AgentScheduler] = None,
                     budget: Optional[BudgetManager] = None,
                     evidence: Optional[EvidenceStore] = None,
                     store: Optional[LocalEventStore] = None) -> InvariantReport:
    if not isinstance(state, CognitiveStateManager):
        raise TypeError("state must be CognitiveStateManager")
    if scheduler is not None and not isinstance(scheduler, AgentScheduler):
        raise TypeError("scheduler must be AgentScheduler or None")
    if budget is not None and not isinstance(budget, BudgetManager):
        raise TypeError("budget must be BudgetManager or None")
    if evidence is not None and not isinstance(evidence, EvidenceStore):
        raise TypeError("evidence must be EvidenceStore or None")
    if store is not None and not isinstance(store, LocalEventStore):
        raise TypeError("store must be LocalEventStore or None")
    issues = []
    snap = state.snapshot()
    payload = snap.checkpoint.state
    status = snap.checkpoint.status

    spec_ids = []
    specs_by_id = {}
    specs = payload.get("task_specs", [])
    if not isinstance(specs, list):
        issues.append(InvariantIssue("INVALID_TASK_SPECS", "task_specs must be a list"))
        specs = []
    for spec in specs:
        if not isinstance(spec, dict) or not isinstance(spec.get("task_id"), str) or not spec["task_id"].strip():
            issues.append(InvariantIssue("INVALID_TASK_IDENTITY", "task specification identity is invalid"))
            continue
        if spec["task_id"] in spec_ids:
            issues.append(InvariantIssue("DUPLICATE_TASK", f"duplicate task identity: {spec['task_id']}"))
        spec_ids.append(spec["task_id"])
        specs_by_id[spec["task_id"]] = spec

    dependency_issues = _dependency_issues(specs_by_id)
    issues.extend(dependency_issues)

    dispatch = payload.get("dispatch_assignments", [])
    dispatch_by_task = {}
    dispatch_status = {}
    assignments = set()
    if not isinstance(dispatch, list):
        issues.append(InvariantIssue("INVALID_DISPATCH_STATE", "dispatch_assignments must be a list"))
        dispatch = []
    for record in dispatch:
        if not isinstance(record, dict):
            issues.append(InvariantIssue("MALFORMED_DISPATCH", "dispatch record is not a dict"))
            continue
        task_id = record.get("task_id")
        assignment_id = record.get("assignment_id")
        if task_id not in spec_ids:
            issues.append(InvariantIssue("UNDECLARED_DISPATCH",
                                         f"dispatch record for undeclared task: {task_id}"))
        if task_id in dispatch_by_task:
            issues.append(InvariantIssue("DUPLICATE_DISPATCH",
                                         f"duplicate dispatch record for task: {task_id}"))
        if not isinstance(assignment_id, str) or not assignment_id.strip():
            issues.append(InvariantIssue("MISSING_ASSIGNMENT_ID",
                                         f"dispatch record has no assignment ID for task: {task_id}"))
        elif assignment_id in assignments:
            issues.append(InvariantIssue("DUPLICATE_ASSIGNMENT", f"duplicate assignment: {assignment_id}"))
        else:
            assignments.add(assignment_id)
        if record.get("status") not in {s.value for s in TaskStatus}:
            issues.append(InvariantIssue("INVALID_DISPATCH_STATUS",
                                         f"invalid dispatch status for task: {task_id}"))
        dispatch_by_task[task_id] = record
        dispatch_status[task_id] = record.get("status")

    started = payload.get("execution_started_assignment_ids", [])
    started_set = set()
    if not isinstance(started, list):
        issues.append(InvariantIssue("INVALID_STARTED_STATE",
                                     "execution_started_assignment_ids must be a list"))
        started = []
    for assignment_id in started:
        if not isinstance(assignment_id, str) or not assignment_id.strip():
            issues.append(InvariantIssue("INVALID_STARTED_ID", "started assignment ID is invalid"))
            continue
        if assignment_id in started_set:
            issues.append(InvariantIssue("DUPLICATE_STARTED_ID",
                                         f"duplicate started assignment: {assignment_id}"))
        started_set.add(assignment_id)
        if assignment_id not in assignments:
            issues.append(InvariantIssue("STARTED_WITHOUT_DISPATCH",
                                         f"started assignment has no dispatch record: {assignment_id}"))
    for task_id, task_status in dispatch_status.items():
        assignment_id = dispatch_by_task[task_id].get("assignment_id")
        if task_status in {"RUNNING", "SUCCEEDED", "FAILED"} and assignment_id not in started_set:
            issues.append(InvariantIssue("UNSTARTED_TERMINAL",
                                         f"task {task_id} is {task_status} without a start record"))

    receipts = payload.get("agent_results", [])
    if not isinstance(receipts, list):
        issues.append(InvariantIssue("INVALID_RECEIPTS", "agent_results must be a list"))
        receipts = []
    receipt_by_task = {}
    for receipt in receipts:
        if not isinstance(receipt, dict) or not isinstance(receipt.get("task_id"), str):
            issues.append(InvariantIssue("MALFORMED_RECEIPT", "result receipt is malformed"))
            continue
        task_id = receipt["task_id"]
        if task_id in receipt_by_task:
            issues.append(InvariantIssue("DUPLICATE_RECEIPT", f"duplicate result receipt: {task_id}"))
        receipt_by_task[task_id] = receipt
        if task_id not in dispatch_status:
            issues.append(InvariantIssue("RECEIPT_WITHOUT_DISPATCH",
                                         f"result receipt has no dispatch record: {task_id}"))
            continue
        task_status = dispatch_status[task_id]
        success = str(receipt.get("status", "")).casefold() in _SUCCESS_RECEIPTS
        if task_status not in {"SUCCEEDED", "FAILED"}:
            issues.append(InvariantIssue("RECEIPT_FOR_ACTIVE_TASK",
                                         f"receipt recorded while task {task_id} is {task_status}"))
        elif task_status == "SUCCEEDED" and not success:
            issues.append(InvariantIssue("RECEIPT_STATUS_DIVERGENCE",
                                         f"task {task_id} succeeded but receipt reports failure"))
        elif task_status == "FAILED" and success:
            issues.append(InvariantIssue("RECEIPT_STATUS_DIVERGENCE",
                                         f"task {task_id} failed but receipt reports success"))
        if evidence is not None:
            refs = list(receipt.get("evidence_refs") or [])
            for claim in receipt.get("claims", []) if isinstance(receipt.get("claims", []), list) else []:
                if isinstance(claim, dict):
                    refs.extend(claim.get("evidence_refs") or [])
            for ref in sorted({ref for ref in refs if isinstance(ref, str)}):
                if evidence.get(ref) is None:
                    issues.append(InvariantIssue("RECEIPT_EVIDENCE_MISSING",
                                                 f"receipt for {task_id} references missing evidence: {ref}"))
    for task_id, task_status in dispatch_status.items():
        if task_status in {"SUCCEEDED", "FAILED"} and task_id not in receipt_by_task:
            issues.append(InvariantIssue("TERMINAL_WITHOUT_RECEIPT",
                                         f"terminal task has no result receipt: {task_id}"))

    if scheduler is not None:
        snapshot = scheduler.snapshot()
        for task_id, record in snapshot.items():
            if task_id not in dispatch_status:
                if task_id not in spec_ids:
                    issues.append(InvariantIssue("SCHEDULER_TASK_UNDECLARED",
                                                 f"scheduler contains undeclared task: {task_id}"))
                # A declared task that is still QUEUED has simply not been
                # dispatched yet; that is a valid pre-delegation state.
                continue
            state_status = dispatch_status[task_id]
            if record["status"] != state_status:
                issues.append(InvariantIssue("SCHEDULER_STATE_MISMATCH",
                                             f"{task_id}: scheduler {record['status']} vs state {state_status}"))
            state_assignment = dispatch_by_task[task_id].get("assignment_id")
            if record.get("assignment_id") != state_assignment:
                issues.append(InvariantIssue("ASSIGNMENT_MISMATCH",
                                             f"{task_id}: assignment identity differs between owners"))
            if record.get("agent_id") != dispatch_by_task[task_id].get("agent_id"):
                issues.append(InvariantIssue("ASSIGNMENT_MISMATCH",
                                             f"{task_id}: assigned agent differs between owners"))
        # Dependency semantics hold in every phase: a started or terminal task
        # must have satisfied dependencies, a blocked task must trace to a
        # failed dependency, and a queued task must not sit behind a failure.
        for task_id, record in snapshot.items():
            spec = specs_by_id.get(task_id)
            if spec is None:
                continue
            dependencies = spec.get("dependencies", [])
            if not isinstance(dependencies, list):
                continue
            live = record["status"]
            dep_states = {dep: snapshot.get(dep, {}).get("status")
                          for dep in dependencies}
            if live in {"ASSIGNED", "RUNNING", "SUCCEEDED", "FAILED"}:
                unmet = sorted(dep for dep, dep_state in dep_states.items()
                               if dep_state != "SUCCEEDED")
                if unmet:
                    issues.append(InvariantIssue(
                        "DEPENDENCY_SATISFACTION",
                        f"task {task_id} is {live} with unsatisfied dependencies: {unmet}"))
            elif live == "BLOCKED":
                if not dependencies:
                    issues.append(InvariantIssue(
                        "BLOCKED_WITHOUT_DEPENDENCY",
                        f"task {task_id} is BLOCKED without dependencies"))
                elif not any(dep_state in {"FAILED", "BLOCKED", "CANCELLED"}
                             for dep_state in dep_states.values()):
                    issues.append(InvariantIssue(
                        "BLOCKED_WITHOUT_FAILED_DEPENDENCY",
                        f"task {task_id} is BLOCKED without a failed dependency"))
            elif live == "QUEUED":
                failed = sorted(dep for dep, dep_state in dep_states.items()
                                if dep_state in {"FAILED", "BLOCKED", "CANCELLED"})
                if failed:
                    issues.append(InvariantIssue(
                        "QUEUED_WITH_FAILED_DEPENDENCY",
                        f"task {task_id} is QUEUED behind failed dependencies: {failed}"))
        if status in _POST_EXECUTION:
            active = [tid for tid, record in snapshot.items() if record["status"] not in _TERMINAL_TASKS]
            if active:
                issues.append(InvariantIssue("ACTIVE_TASK_AFTER_EXECUTION",
                                             f"tasks are not terminal in {status.value}: {sorted(active)}"))

    if status is CycleStatus.COMPLETED:
        summary = payload.get("verification_summary")
        if not isinstance(summary, dict):
            issues.append(InvariantIssue("COMPLETED_WITHOUT_SUMMARY", "completion has no verification summary"))
        else:
            results = summary.get("criteria_results")
            if summary.get("verification_complete") is not True:
                issues.append(InvariantIssue("COMPLETED_WITHOUT_VERIFICATION",
                                             "completion recorded without a complete verification"))
            if not isinstance(results, list) or not results:
                issues.append(InvariantIssue("COMPLETED_WITHOUT_CRITERIA",
                                             "completion recorded without criteria results"))
            elif any(not isinstance(item, dict) or item.get("met") is not True for item in results):
                issues.append(InvariantIssue("COMPLETED_WITH_UNMET_CRITERIA",
                                             "completion recorded with unmet criteria"))
            if summary.get("unresolved_criteria"):
                issues.append(InvariantIssue("COMPLETED_WITH_UNRESOLVED",
                                             "completion recorded with unresolved criteria"))
        if scheduler is not None:
            unresolved = [tid for tid, record in scheduler.snapshot().items()
                          if record["status"] in {"FAILED", "BLOCKED"}]
            if unresolved:
                issues.append(InvariantIssue("COMPLETED_WITH_FAILED_TASKS",
                                             f"completion with failed/blocked tasks: {sorted(unresolved)}"))

    if budget is not None:
        limits = budget.limits
        usage = budget.usage
        for name in ("steps", "retries", "calls", "tokens"):
            value = getattr(usage, name)
            maximum = getattr(limits, f"max_{name}")
            if value < 0:
                issues.append(InvariantIssue("NEGATIVE_BUDGET", f"{name} usage is negative"))
            if value > maximum:
                issues.append(InvariantIssue("BUDGET_OVERRUN", f"{name} usage {value} exceeds {maximum}"))
        if scheduler is not None and scheduler.budget is not None and scheduler.budget is not budget:
            issues.append(InvariantIssue("SPLIT_BUDGET",
                                         "scheduler and runtime use different budget counters"))
        if scheduler is not None and scheduler.budget is None and budget is not None:
            issues.append(InvariantIssue("BUDGET_BYPASS",
                                         "runtime has a budget but scheduler can bypass it"))

    if evidence is not None:
        for record in evidence.list_records():
            if not isinstance(record.status, EvidenceStatus):
                issues.append(InvariantIssue("INVALID_EVIDENCE_STATUS",
                                             f"evidence has invalid status: {record.evidence_id}"))
        for ref in snap.checkpoint.evidence_ids:
            if evidence.get(ref) is None:
                issues.append(InvariantIssue("MISSING_EVIDENCE",
                                             f"checkpoint declares missing evidence: {ref}"))

    if store is not None:
        try:
            store.verify()
        except Exception as exc:
            issues.append(InvariantIssue("JOURNAL_INTEGRITY", f"journal chain failed: {type(exc).__name__}"))
        for operation in store.operations(cycle_id=snap.checkpoint.cycle_id):
            if operation["state"] not in {"PREPARED", "APPLIED", "COMMITTED", "ABORTED"}:
                issues.append(InvariantIssue("UNKNOWN_OPERATION_STATE",
                                             f"operation {operation['op_id']} has state {operation['state']}"))
            if operation["state"] in {"PREPARED", "APPLIED"}:
                issues.append(InvariantIssue("UNFINISHED_OPERATION",
                                             f"operation {operation['op_id']} is {operation['state']}"))
    return InvariantReport(not issues, tuple(issues))
