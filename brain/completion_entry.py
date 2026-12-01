"""Guarded completion boundary requiring a recorded, fully met verification summary."""
import time
from dataclasses import dataclass
from .contracts import CycleStatus, EvidenceStatus
from .cognitive_state_manager import CognitiveStateManager
from .cycle_kernel import CycleKernel
from .evidence_store import EvidenceStore
from .task_orchestrator import AgentScheduler


@dataclass(frozen=True)
class CompletionEntryReport:
    completed: bool
    state_revision: int | None
    reason: str


def _revalidate_evidence(results, evidence: EvidenceStore, now: float | None) -> str | None:
    """Return a refusal reason if verified evidence no longer supports completion."""
    effective_now = time.time() if now is None else now
    for item in results:
        for ref in item["evidence_refs"]:
            record = evidence.get(ref)
            if record is None:
                return f"evidence referenced at verification is missing: {ref}"
            if record.expires_at is not None and record.expires_at <= effective_now:
                return f"evidence referenced at verification has expired: {ref}"
            if record.status != EvidenceStatus.SUPPORTED:
                return (f"evidence referenced at verification is no longer supported: "
                        f"{ref} ({record.status.value})")
    return None


def _revalidate_execution(scheduler: AgentScheduler, results) -> str | None:
    """Return a refusal reason if scheduled work is unresolved at completion time."""
    snapshot = scheduler.snapshot()
    if not snapshot:
        return "no scheduled tasks exist to justify completion"
    active = [tid for tid, task in snapshot.items()
              if task["status"] not in {"SUCCEEDED", "FAILED", "BLOCKED", "CANCELLED"}]
    if active:
        return f"scheduled tasks are still active: {sorted(active)}"
    unresolved = [tid for tid, task in snapshot.items()
                  if task["status"] in {"FAILED", "BLOCKED"}]
    if unresolved:
        return f"scheduled tasks failed or are blocked: {sorted(unresolved)}"
    return None


def complete_cycle(state: CognitiveStateManager, *, kernel: CycleKernel | None = None,
                  expected_revision: int | None = None,
                  evidence: EvidenceStore | None = None,
                  scheduler: AgentScheduler | None = None,
                  now: float | None = None) -> CompletionEntryReport:
    if not isinstance(state, CognitiveStateManager):
        raise TypeError("state must be CognitiveStateManager")
    if kernel is not None and (not isinstance(kernel, CycleKernel) or kernel.state is not state):
        raise TypeError("kernel must own the supplied CognitiveStateManager")
    if evidence is not None and not isinstance(evidence, EvidenceStore):
        raise TypeError("evidence must be EvidenceStore or None")
    if scheduler is not None and not isinstance(scheduler, AgentScheduler):
        raise TypeError("scheduler must be AgentScheduler or None")
    if now is not None and (isinstance(now, bool) or not isinstance(now, (int, float)) or now < 0):
        raise ValueError("now must be a non-negative number or None")
    if state.status != CycleStatus.REFLECTING:
        raise RuntimeError("completion requires REFLECTING")
    snap=state.snapshot()
    if expected_revision is not None and snap.revision != expected_revision:
        raise RuntimeError("state revision conflict before completion")
    summary=snap.checkpoint.state.get("verification_summary")
    if not isinstance(summary,dict):
        return CompletionEntryReport(False,None,"verification summary missing or malformed")
    results=summary.get("criteria_results")
    unresolved=summary.get("unresolved_criteria")
    if summary.get("verification_complete") is not True or not isinstance(results,list) or not results:
        return CompletionEntryReport(False,None,"verification criteria are not fully met")
    if not isinstance(unresolved,list) or unresolved:
        return CompletionEntryReport(False,None,"unresolved criteria remain")
    if any(not isinstance(item,str) or not item.strip() for item in unresolved):
        return CompletionEntryReport(False,None,"unresolved criterion identifiers malformed")
    seen=set()
    for item in results:
        if not isinstance(item,dict) or item.get("met") is not True:
            return CompletionEntryReport(False,None,"criterion result malformed or unmet")
        criterion_id=item.get("criterion_id")
        reason=item.get("reason")
        refs=item.get("evidence_refs")
        if not isinstance(criterion_id,str) or not criterion_id.strip() or criterion_id in seen:
            return CompletionEntryReport(False,None,"criterion identifier missing or duplicated")
        seen.add(criterion_id)
        if not isinstance(reason,str) or not reason.strip():
            return CompletionEntryReport(False,None,"criterion rationale malformed")
        if not isinstance(refs,list) or any(not isinstance(ref,str) or not ref.strip() for ref in refs):
            return CompletionEntryReport(False,None,"criterion evidence references malformed")
    # The recorded summary is a claim about the past. Re-check the durable
    # owners now: evidence may have been downgraded/expired and tasks may still
    # be active since reflection was recorded.
    if evidence is not None:
        refusal = _revalidate_evidence(results, evidence, now)
        if refusal is not None:
            return CompletionEntryReport(False,None,refusal)
    if scheduler is not None:
        refusal = _revalidate_execution(scheduler, results)
        if refusal is not None:
            return CompletionEntryReport(False,None,refusal)
    if kernel is not None:
        report=kernel.transition(CycleStatus.COMPLETED,reason="recorded verification criteria met",
                                success_criteria_met=True,verification_passed=True,
                                expected_revision=snap.revision)
        return CompletionEntryReport(report.transitioned,report.revision,
                                    report.reason if report.transitioned else "kernel refused completion")
    state.transition(CycleStatus.COMPLETED,reason="recorded verification criteria met",
                     success_criteria_met=True,verification_passed=True,
                     expected_revision=snap.revision)
    return CompletionEntryReport(True,state.revision,"cycle completed after explicit criteria gate")
