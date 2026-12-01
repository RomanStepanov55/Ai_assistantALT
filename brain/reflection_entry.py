"""Reflection entry for a cycle after explicit criteria verification.

Reflection is a bounded summary of outcome, unresolved criteria and evidence;
it does not rewrite evidence or imply that completion criteria passed.
"""
from dataclasses import dataclass
from .contracts import CycleStatus
from .cognitive_state_manager import CognitiveStateManager
from .evidence_store import EvidenceStore
from .cycle_verification import evaluate_cycle_criteria, CycleVerificationReport


@dataclass(frozen=True)
class ReflectionEntryReport:
    entered: bool
    verification: CycleVerificationReport
    state_revision: int | None
    reason: str


def enter_reflection(state: CognitiveStateManager, evidence: EvidenceStore, criteria,
                    *, expected_revision: int | None = None,
                    now: float | None = None) -> ReflectionEntryReport:
    if not isinstance(state, CognitiveStateManager):
        raise TypeError("state must be CognitiveStateManager")
    if state.status != CycleStatus.VERIFYING:
        raise RuntimeError("reflection entry requires VERIFYING")
    if expected_revision is not None and expected_revision != state.revision:
        raise RuntimeError("state revision conflict before reflection")
    verification = evaluate_cycle_criteria(state, evidence, criteria, now=now)
    if not verification.evaluated or verification.completion is None:
        return ReflectionEntryReport(False, verification, None,
                                    "verification evaluation failed; reflection entry refused")
    completion = verification.completion
    summary = {
        "verification_complete": completion.complete,
        "unresolved_criteria": list(completion.unresolved),
        "criteria_results": [
            {"criterion_id": r.criterion_id, "met": r.met, "reason": r.reason,
             "evidence_refs": list(r.evidence_refs)}
            for r in completion.results
        ],
    }
    # Sequential updates are guarded by revision; not a multi-store transaction.
    new_revision = state.update_state({"verification_summary": summary},
                                     expected_revision=state.revision)
    transition = state.transition(CycleStatus.REFLECTING, reason="criteria evaluation recorded",
                                 expected_revision=new_revision)
    return ReflectionEntryReport(True, verification, state.revision,
        "entered REFLECTING; success criteria " + ("met" if completion.complete else "remain unresolved"))
