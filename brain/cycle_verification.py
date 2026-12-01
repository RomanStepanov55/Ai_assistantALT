"""Evaluate declared cycle success criteria from ingested summaries and evidence.

This is a deterministic check. It neither upgrades evidence nor advances lifecycle.
"""
from dataclasses import dataclass
from .contracts import AgentResult,Claim,CycleStatus
from .cognitive_state_manager import CognitiveStateManager
from .completion_manager import CompletionManager,CompletionReport
from .evidence_store import EvidenceStore


@dataclass(frozen=True)
class CycleVerificationReport:
    evaluated: bool
    completion: CompletionReport | None
    result_errors: tuple
    reason: str


def _restore_results(payload):
    entries=payload.get("agent_results",[])
    if not isinstance(entries,list):
        return [],("agent_results state field is malformed",)
    results=[];errors=[]
    for i,entry in enumerate(entries):
        if not isinstance(entry,dict):
            errors.append(f"result entry {i} is not a dict");continue
        try:
            claims=[Claim(**c) for c in entry.get("claims",[])]
            results.append(AgentResult(agent_id=entry["agent_id"],task_id=entry["task_id"],
              status=entry["status"],claims=claims,evidence_refs=entry.get("evidence_refs",[]),
              assumptions=entry.get("assumptions",[]),uncertainties=entry.get("uncertainties",[]),
              errors=entry.get("errors",[]),confidence=entry.get("confidence")))
        except (KeyError,TypeError,ValueError) as exc:
            errors.append(f"result entry {i} invalid: {type(exc).__name__}")
    return results,tuple(errors)


def evaluate_cycle_criteria(state: CognitiveStateManager,evidence: EvidenceStore,criteria,*,now: float | None = None) -> CycleVerificationReport:
    if not isinstance(state,CognitiveStateManager):
        raise TypeError("state must be CognitiveStateManager")
    if not isinstance(evidence,EvidenceStore):
        raise TypeError("evidence must be EvidenceStore")
    if state.status!=CycleStatus.VERIFYING:
        raise RuntimeError("criteria evaluation requires cycle status VERIFYING")
    if not isinstance(criteria,(list,tuple)):
        raise TypeError("criteria must be list or tuple")
    snap=state.snapshot()
    results,errors=_restore_results(snap.checkpoint.state)
    if errors:
        return CycleVerificationReport(False,None,errors,"malformed ingested results; criteria evaluation refused")
    completion=CompletionManager(evidence).evaluate(criteria,agent_results=results,
                                                    require_evidence=True,now=now)
    return CycleVerificationReport(True,completion,(),"criteria evaluated; verification outcome is explicit in the report")
