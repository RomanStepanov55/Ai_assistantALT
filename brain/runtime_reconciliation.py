"""Bounded journal/checkpoint reconciliation for ACA 2.0 cycles.

Reconciliation answers one question: does the durable checkpoint, the operation
journal, the reconstructed scheduler and the recorded lifecycle agree well enough
that local bookkeeping may continue without inventing or repeating work?

It is deliberately narrow:

* it never executes, retries or replays an external action;
* it never mutates an owner;
* it only classifies mismatches and proposes bookkeeping candidates.

An ``APPLIED`` operation whose durable snapshot is at or beyond its recorded
revision is a *finalization* candidate: committing the marker changes no owner.
Every other mismatch is reported for manual review. A report is ``safe`` only
when no area diverged and no candidate needs manual review.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .budget_manager import BudgetManager
from .contracts import CycleCheckpoint, CycleStatus, EvidenceStatus
from .evidence_store import EvidenceStore
from .local_event_store import LocalEventStore
from .runtime_events import ENVELOPE_EVENTS
from .task_orchestrator import AgentScheduler, TaskStatus

OK = "OK"
PENDING = "PENDING"
DIVERGED = "DIVERGED"
UNAVAILABLE = "UNAVAILABLE"

FINALIZE = "FINALIZE"
MANUAL_REVIEW = "MANUAL_REVIEW"
IGNORE = "IGNORE"

_ACTIVE = {TaskStatus.ASSIGNED.value, TaskStatus.RUNNING.value}
_TERMINAL = {TaskStatus.SUCCEEDED.value, TaskStatus.FAILED.value,
             TaskStatus.BLOCKED.value, TaskStatus.CANCELLED.value}
_PRE_EXECUTION = {CycleStatus.CREATED, CycleStatus.UNDERSTANDING,
                  CycleStatus.RETRIEVING, CycleStatus.REASONING,
                  CycleStatus.PLANNING}


@dataclass(frozen=True)
class AreaVerdict:
    area: str
    verdict: str
    detail: str = ""


@dataclass(frozen=True)
class OperationCandidate:
    op_id: str
    kind: str
    state: str
    action: str
    reason: str


@dataclass(frozen=True)
class EvidenceFinding:
    """A non-fatal observation about evidence freshness or support."""

    evidence_id: str
    category: str  # unavailable | contradicted | expired | unsupported | not_durable
    detail: str


@dataclass(frozen=True)
class ReconciliationReport:
    safe: bool
    requires_reconciliation: bool
    checkpoint_revision: Optional[int]
    state_revision: Optional[int]
    journal_anchor: Optional[int]
    applied_sequence: tuple
    areas: tuple
    candidates: tuple
    issues: tuple
    evidence_findings: tuple = ()

    @property
    def verdicts(self) -> dict:
        return {area.area: area.verdict for area in self.areas}

    @property
    def pending_finalization(self) -> tuple:
        return tuple(c.op_id for c in self.candidates if c.action == FINALIZE)

    @property
    def manual_review(self) -> tuple:
        return tuple(c.op_id for c in self.candidates if c.action == MANUAL_REVIEW)


def _failed_report(reason: str, *, anchor=None) -> ReconciliationReport:
    return ReconciliationReport(
        False, True, None, None, anchor, (),
        (AreaVerdict("checkpoint", UNAVAILABLE, reason),),
        (), (reason,))


def _receipt_references(payload: dict) -> tuple:
    refs = []
    receipts = payload.get("agent_results", [])
    if not isinstance(receipts, list):
        return ()
    for receipt in receipts:
        if not isinstance(receipt, dict):
            continue
        for ref in receipt.get("evidence_refs") or []:
            if isinstance(ref, str):
                refs.append(ref)
        claims = receipt.get("claims")
        if isinstance(claims, list):
            for claim in claims:
                if isinstance(claim, dict):
                    for ref in claim.get("evidence_refs") or []:
                        if isinstance(ref, str):
                            refs.append(ref)
    return tuple(sorted(set(refs)))


def evidence_health(checkpoint: CycleCheckpoint, payload: dict, extras: dict, *,
                    durable: Optional[dict]) -> tuple:
    """Compare the checkpoint's evidence view with the durable evidence store.

    Returns ``(issues, findings, store)``. ``issues`` are durability problems;
    ``findings`` classify evidence state for humans without necessarily failing
    recovery. ``store`` is the reconstructed evidence view, or ``None`` when the
    snapshot cannot be trusted.
    """
    from .contracts import EvidenceStatus
    from .evidence_store import EvidenceStore

    snapshot = extras.get("evidence") if isinstance(extras, dict) else None
    issues = []
    findings = []
    records = {}
    if snapshot is not None:
        if not isinstance(snapshot, dict):
            return (["evidence snapshot is not a dict"], [], None)
        try:
            extras_store = EvidenceStore.from_snapshot(snapshot)
        except Exception as exc:
            return ([f"evidence snapshot is invalid: {type(exc).__name__}"], [], None)
        records = {record.evidence_id: snapshot[record.evidence_id]
                   for record in extras_store.list_records()}
    if durable:
        from .local_event_store import _canonical
        for evidence_id, payload_record in durable.items():
            if evidence_id in records and _canonical(records[evidence_id]) != _canonical(payload_record):
                issues.append(
                    f"evidence {evidence_id} differs between the checkpoint snapshot "
                    "and the durable evidence store")
                findings.append(EvidenceFinding(
                    evidence_id, "not_durable",
                    "durable copy disagrees with the checkpoint copy"))
            records[evidence_id] = payload_record
    if snapshot is not None and durable is not None:
        for evidence_id in sorted(set(records) - set(durable)):
            issues.append(
                f"evidence {evidence_id} is in the checkpoint snapshot but has no "
                "durable evidence record")
            findings.append(EvidenceFinding(
                evidence_id, "not_durable", "no durable evidence row"))
    try:
        store = EvidenceStore.from_snapshot(records)
    except Exception as exc:
        return (issues + [f"merged evidence view is invalid: {type(exc).__name__}"], findings, None)

    referenced = set(checkpoint.evidence_ids) | set(_receipt_references(payload))
    for evidence_id in sorted(referenced):
        record = store.get(evidence_id)
        if record is None:
            issues.append(f"missing evidence referenced by the cycle: {evidence_id}")
            findings.append(EvidenceFinding(
                evidence_id, "unavailable", "referenced but not recorded"))
            continue
        if record.status is EvidenceStatus.EXPIRED:
            issues.append(f"expired evidence is still referenced: {evidence_id}")
            findings.append(EvidenceFinding(
                evidence_id, "expired", "status EXPIRED but referenced"))
        elif record.status is EvidenceStatus.CONTRADICTED:
            issues.append(f"contradicted evidence is still referenced: {evidence_id}")
            findings.append(EvidenceFinding(
                evidence_id, "contradicted", "status CONTRADICTED but referenced"))
        elif record.status in {EvidenceStatus.UNVERIFIED, EvidenceStatus.INCONCLUSIVE}:
            findings.append(EvidenceFinding(
                evidence_id, "unsupported",
                f"status {record.status.value}; not treated as support"))
    return (issues, findings, store)


def _check_lifecycle(checkpoint: CycleCheckpoint, payload: dict, *,
                     scheduler: Optional[AgentScheduler]) -> tuple:
    """Return (verdict, issues) for the recorded lifecycle marker."""
    issues = []
    status = checkpoint.status
    started = payload.get("execution_started_assignment_ids", [])
    if not isinstance(started, list):
        issues.append("execution_started_assignment_ids is not a list")
        started = []
    dispatch = payload.get("dispatch_assignments", [])
    if not isinstance(dispatch, list):
        issues.append("dispatch_assignments is not a list")
        dispatch = []
    if status in _PRE_EXECUTION:
        if dispatch:
            issues.append(f"dispatch records exist in {status.value}")
        if started:
            issues.append(f"start records exist in {status.value}")
    if status is CycleStatus.DELEGATING and started:
        issues.append("start records exist before EXECUTING")
    if status is CycleStatus.EXECUTING and not started:
        issues.append("EXECUTING has no recorded start")
    if scheduler is not None:
        records = scheduler.snapshot()
        if status in {CycleStatus.VERIFYING, CycleStatus.REFLECTING,
                      CycleStatus.COMPLETED}:
            unfinished = sorted(tid for tid, record in records.items()
                                if record["status"] not in _TERMINAL)
            if unfinished:
                issues.append(
                    f"tasks are not terminal in {status.value}: {unfinished}")
        if status is CycleStatus.COMPLETED:
            unresolved = sorted(tid for tid, record in records.items()
                                if record["status"] in {TaskStatus.FAILED.value,
                                                        TaskStatus.BLOCKED.value})
            if unresolved:
                issues.append(f"completion recorded with failed/blocked tasks: {unresolved}")
            summary = payload.get("verification_summary")
            if not isinstance(summary, dict):
                issues.append("completion has no verification summary")
            else:
                results = summary.get("criteria_results")
                if summary.get("verification_complete") is not True:
                    issues.append("completion has no complete verification")
                if not isinstance(results, list) or not results:
                    issues.append("completion has no criteria results")
                elif any(not isinstance(item, dict) or item.get("met") is not True
                         for item in results):
                    issues.append("completion has unmet criteria")
                if summary.get("unresolved_criteria"):
                    issues.append("completion has unresolved criteria")
    return issues


def _check_owner_alignment(payload: dict, scheduler: AgentScheduler) -> tuple:
    """Cross-check dispatch records against the reconstructed scheduler."""
    issues = []
    dispatch = payload.get("dispatch_assignments", [])
    if not isinstance(dispatch, list):
        return ("dispatch_assignments is not a list",)
    state_records = {}
    for record in dispatch:
        if not isinstance(record, dict) or not isinstance(record.get("task_id"), str):
            issues.append("dispatch record has no task identity")
            continue
        state_records[record["task_id"]] = record
    snapshot = scheduler.snapshot()
    for task_id, record in snapshot.items():
        state_record = state_records.get(task_id)
        if state_record is None:
            if record["status"] in _ACTIVE or record["status"] in {
                    TaskStatus.SUCCEEDED.value, TaskStatus.FAILED.value}:
                issues.append(
                    f"scheduler task {task_id} is {record['status']} without a dispatch record")
            continue
        if record["status"] != state_record.get("status"):
            issues.append(
                f"{task_id}: scheduler {record['status']} vs state {state_record.get('status')}")
        if record.get("assignment_id") != state_record.get("assignment_id"):
            issues.append(f"{task_id}: assignment identity differs between owners")
        if record.get("agent_id") != state_record.get("agent_id"):
            issues.append(f"{task_id}: assigned agent differs between owners")
    for task_id in state_records:
        if task_id not in snapshot:
            issues.append(f"dispatch record for undeclared scheduler task: {task_id}")
    return tuple(issues)


def _check_budget(extras: dict) -> tuple:
    snapshot = extras.get("budget") if isinstance(extras, dict) else None
    if snapshot is None:
        return ()
    try:
        budget = BudgetManager.from_snapshot(snapshot)
    except Exception as exc:
        # A rejected snapshot is already divergent; still name the raw overflow
        # when the numbers allow it so the operator sees what is wrong.
        limits = snapshot.get("limits") if isinstance(snapshot, dict) else None
        usage = snapshot.get("usage") if isinstance(snapshot, dict) else None
        details = []
        if isinstance(limits, dict) and isinstance(usage, dict):
            for name in ("steps", "retries", "calls", "tokens"):
                value, maximum = usage.get(name), limits.get(f"max_{name}")
                if (isinstance(value, int) and not isinstance(value, bool)
                        and isinstance(maximum, int) and not isinstance(maximum, bool)
                        and value > maximum):
                    details.append(f"budget {name} usage {value} exceeds {maximum}")
        return tuple(details) or (
            f"budget snapshot is invalid: {type(exc).__name__}",)
    issues = []
    for name in ("steps", "retries", "calls", "tokens"):
        value = getattr(budget.usage, name)
        maximum = getattr(budget.limits, f"max_{name}")
        if value < 0:
            issues.append(f"budget {name} usage is negative")
        if value > maximum:
            issues.append(f"budget {name} usage {value} exceeds {maximum}")
    return tuple(issues)


def _durable_evidence(store: LocalEventStore, cycle_id: str) -> tuple:
    """Return ``(records_or_None, error_or_None)`` for the durable evidence view."""
    try:
        return store.load_evidence(cycle_id), None
    except Exception as exc:
        return None, f"durable evidence is unreadable: {type(exc).__name__}"


def reconcile(*, store: LocalEventStore, cycle_id: str,
              state=None, scheduler: Optional[AgentScheduler] = None,
              snapshot_validator=None) -> ReconciliationReport:
    """Classify a durable checkpoint against its journal and reconstructed owners.

    ``snapshot_validator`` is an optional callable
    ``(payload, checkpoint, evidence, budget) -> list[str]`` supplied by the
    runtime so the slow, detailed state-schema checks stay in one place.
    """
    if not isinstance(store, LocalEventStore):
        raise TypeError("store must be LocalEventStore")
    if not isinstance(cycle_id, str) or not cycle_id.strip():
        raise ValueError("cycle_id must be non-empty")
    try:
        loaded = store.load_runtime_checkpoint(cycle_id)
    except Exception as exc:
        return _failed_report(
            f"runtime checkpoint could not be loaded: {type(exc).__name__}")
    if loaded is None:
        return _failed_report("runtime checkpoint is missing")
    payload = loaded["payload"]
    anchor = loaded.get("journal_seq")
    try:
        checkpoint = CycleCheckpoint.from_dict(payload["checkpoint"])
        revision = payload["revision"]
        if checkpoint.cycle_id != cycle_id:
            raise ValueError("cycle identity mismatch")
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
            raise ValueError("revision is invalid")
    except Exception as exc:
        return _failed_report(
            f"runtime checkpoint is invalid: {type(exc).__name__}", anchor=anchor)
    extras = payload.get("extras") if isinstance(payload.get("extras"), dict) else {}
    body = checkpoint.state if isinstance(checkpoint.state, dict) else {}

    areas = []
    issues = []

    def record(area, verdict, detail=""):
        areas.append(AreaVerdict(area, verdict, detail))
        if verdict in {DIVERGED, UNAVAILABLE} and detail and detail not in issues:
            issues.append(detail)

    record("checkpoint", OK, f"revision {revision} anchored at journal {anchor}")

    if state is not None:
        state_issues = []
        if getattr(state, "revision", None) != revision:
            state_issues.append(
                f"live state revision {state.revision} differs from checkpoint {revision}")
        if getattr(state, "status", None) != checkpoint.status:
            state_issues.append(
                f"live state status {state.status.value} differs from checkpoint "
                f"{checkpoint.status.value}")
        for issue in state_issues:
            if issue not in issues:
                issues.append(issue)
        record("state", DIVERGED if state_issues else OK,
               "; ".join(state_issues) if state_issues else "live owners match the checkpoint")

    durable_evidence, evidence_error = _durable_evidence(store, cycle_id)
    evidence_issues, evidence_findings, evidence_view = evidence_health(
        checkpoint, body, extras, durable=durable_evidence)
    if evidence_error:
        evidence_issues = [evidence_error, *evidence_issues]

    if snapshot_validator is not None:
        budget = None
        prep_issues = []
        if extras.get("budget") is not None:
            try:
                budget = BudgetManager.from_snapshot(extras["budget"])
            except Exception as exc:
                prep_issues.append(
                    f"budget snapshot is invalid: {type(exc).__name__}")
        try:
            snapshot_reasons = prep_issues + list(
                snapshot_validator(payload, checkpoint, evidence_view, budget))
        except Exception as exc:
            snapshot_reasons = prep_issues + [
                f"snapshot validation failed: {type(exc).__name__}"]
        for reason in snapshot_reasons:
            if reason not in issues:
                issues.append(reason)
        record("snapshot", DIVERGED if snapshot_reasons else OK,
               "; ".join(snapshot_reasons) if snapshot_reasons else "snapshot schema is consistent")

    budget_issues = _check_budget(extras)
    for issue in budget_issues:
        if issue not in issues:
            issues.append(issue)
    record("budget", DIVERGED if budget_issues else OK,
           "; ".join(budget_issues) if budget_issues else "budget usage is within limits")

    for issue in evidence_issues:
        if issue not in issues:
            issues.append(issue)
    record("evidence", DIVERGED if evidence_issues else OK,
           "; ".join(evidence_issues) if evidence_issues else "evidence references resolve")

    lifecycle_issues = _check_lifecycle(checkpoint, body, scheduler=scheduler)
    for issue in lifecycle_issues:
        if issue not in issues:
            issues.append(issue)
    record("lifecycle", DIVERGED if lifecycle_issues else OK,
           "; ".join(lifecycle_issues) if lifecycle_issues else
           f"lifecycle {checkpoint.status.value} is consistent")

    if scheduler is not None:
        alignment_issues = _check_owner_alignment(body, scheduler)
        for issue in alignment_issues:
            if issue not in issues:
                issues.append(issue)
        record("scheduler", DIVERGED if alignment_issues else OK,
               "; ".join(alignment_issues) if alignment_issues else
               "scheduler and state assignments agree")

    try:
        operations = store.operations(cycle_id=cycle_id)
    except Exception as exc:
        operations = []
        record("journal", UNAVAILABLE, f"operation log is unreadable: {type(exc).__name__}")
    else:
        journal_issues = []
        prepare_seqs = [op["prepare_seq"] for op in operations]
        if prepare_seqs != sorted(prepare_seqs):
            journal_issues.append("operation sequence is not increasing")
        if len(prepare_seqs) != len(set(prepare_seqs)):
            journal_issues.append("operation sequence contains duplicates")
        for op in operations:
            if op["state"] == "COMMITTED" and op["prepare_seq"] > anchor:
                journal_issues.append(
                    f"committed operation {op['op_id']} is newer than the durable checkpoint")
        record("journal", DIVERGED if journal_issues else OK,
               "; ".join(journal_issues) if journal_issues else
               f"journal order is valid up to anchor {anchor}")

    candidates = []
    operation_issues = []
    for op in operations:
        op_state = op["state"]
        result = op.get("result") or {}
        revision_recorded = result.get("revision")
        if op_state == "APPLIED":
            durable = (op.get("applied_seq") is not None
                       and op["applied_seq"] <= anchor
                       and isinstance(revision_recorded, int)
                       and not isinstance(revision_recorded, bool)
                       and revision_recorded <= revision
                       and not result.get("needs_reconciliation"))
            if durable:
                candidates.append(OperationCandidate(
                    op["op_id"], op["kind"], op_state, FINALIZE,
                    "applied effect is durably snapshotted; the commit marker is bookkeeping"))
            else:
                candidates.append(OperationCandidate(
                    op["op_id"], op["kind"], op_state, MANUAL_REVIEW,
                    "applied effect is not durably snapshotted; do not replay it"))
                operation_issues.append(
                    f"operation {op['op_id']} was applied but not durably committed")
        elif op_state == "PREPARED":
            candidates.append(OperationCandidate(
                op["op_id"], op["kind"], op_state, MANUAL_REVIEW,
                "intent was recorded but no effect was applied; never replay blindly"))
            operation_issues.append(f"operation {op['op_id']} was prepared but never applied")
        elif op_state == "COMMITTED":
            if op["prepare_seq"] > anchor:
                candidates.append(OperationCandidate(
                    op["op_id"], op["kind"], op_state, MANUAL_REVIEW,
                    "committed operation is newer than the durable checkpoint"))
                operation_issues.append(
                    f"committed operation {op['op_id']} is newer than the durable checkpoint")
            if (isinstance(revision_recorded, int) and not isinstance(revision_recorded, bool)
                    and revision_recorded > revision):
                operation_issues.append(
                    f"committed operation {op['op_id']} is newer than the checkpoint revision")
            candidates.append(OperationCandidate(
                op["op_id"], op["kind"], op_state, IGNORE, "committed and durable"))
        elif op_state == "ABORTED":
            candidates.append(OperationCandidate(
                op["op_id"], op["kind"], op_state, IGNORE, "aborted with no effect"))
        else:
            candidates.append(OperationCandidate(
                op["op_id"], op["kind"], op_state, MANUAL_REVIEW,
                "operation state is unknown"))
            operation_issues.append(f"operation {op['op_id']} has an unknown state")
    for issue in operation_issues:
        if issue not in issues:
            issues.append(issue)
    if any(c.action == MANUAL_REVIEW for c in candidates):
        operations_verdict = DIVERGED
    elif any(c.action == FINALIZE for c in candidates):
        operations_verdict = PENDING
    else:
        operations_verdict = OK
    record("operations", operations_verdict,
           "; ".join(operation_issues) if operation_issues else
           f"{len(candidates)} operations classified")

    try:
        trailing = [event for event in store.events(cycle_id=cycle_id, after_seq=anchor)
                    if event.get("event_type") not in ENVELOPE_EVENTS]
    except Exception as exc:
        trailing = []
        record("tail", UNAVAILABLE, f"journal tail is unreadable: {type(exc).__name__}")
    else:
        if trailing:
            detail = "journal advanced beyond the durable checkpoint"
            if detail not in issues:
                issues.append(detail)
            record("tail", DIVERGED, detail)
        else:
            record("tail", OK, "no state event advanced past the checkpoint")

    applied_sequence = tuple(sorted(
        (op["op_id"], op.get("applied_seq")) for op in operations
        if op.get("applied_seq") is not None))
    state_revision = getattr(state, "revision", revision) if state is not None else revision
    safe = (all(area.verdict in {OK, PENDING} for area in areas)
            and not any(c.action == MANUAL_REVIEW for c in candidates))
    return ReconciliationReport(
        safe, not safe, revision, state_revision, anchor, applied_sequence,
        tuple(areas), tuple(candidates), tuple(issues))
