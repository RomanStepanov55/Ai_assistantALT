"""Guarded completion boundary requiring a recorded, fully met verification summary."""
from dataclasses import dataclass
from .contracts import CycleStatus
from .cognitive_state_manager import CognitiveStateManager
from .cycle_kernel import CycleKernel


@dataclass(frozen=True)
class CompletionEntryReport:
    completed: bool
    state_revision: int | None
    reason: str


def complete_cycle(state: CognitiveStateManager, *, kernel: CycleKernel | None = None,
                  expected_revision: int | None = None) -> CompletionEntryReport:
    if not isinstance(state, CognitiveStateManager):
        raise TypeError("state must be CognitiveStateManager")
    if kernel is not None and (not isinstance(kernel, CycleKernel) or kernel.state is not state):
        raise TypeError("kernel must own the supplied CognitiveStateManager")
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
