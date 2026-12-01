"""Bounded ingestion boundary for agent results into scheduler and cycle state.

This module validates structured results and records their summaries. Evidence is
validated by reference/status; it is never fabricated or auto-marked supported.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .agent_protocol import AgentDescriptor, AgentRegistry, validate_agent_result
from .contracts import AgentResult, CycleStatus
from .cognitive_state_manager import CognitiveStateManager
from .evidence_validator import EvidenceValidator, ValidationReport
from .task_orchestrator import AgentScheduler, TaskStatus


@dataclass(frozen=True)
class IngestionReport:
    accepted: bool
    task_id: str
    agent_id: str
    scheduler_status: Optional[TaskStatus]
    validation_errors: tuple
    evidence_report: Optional[ValidationReport]
    state_revision: Optional[int]
    reason: str


def ingest_agent_result(result: AgentResult, *, state: CognitiveStateManager,
                        scheduler: AgentScheduler, agents: AgentRegistry,
                        evidence_validator: EvidenceValidator,
                        journal_bridge=None) -> IngestionReport:
    """Accept only a matching active assignment with a registered enabled agent."""
    if not isinstance(result, AgentResult):
        raise TypeError("result must be AgentResult")
    if not isinstance(state, CognitiveStateManager):
        raise TypeError("state must be CognitiveStateManager")
    if not isinstance(scheduler, AgentScheduler):
        raise TypeError("scheduler must be AgentScheduler")
    if not isinstance(agents, AgentRegistry):
        raise TypeError("agents must be AgentRegistry")
    if not isinstance(evidence_validator, EvidenceValidator):
        raise TypeError("evidence_validator must be EvidenceValidator")
    if journal_bridge is not None and not hasattr(journal_bridge, "store"):
        raise TypeError("journal_bridge must expose a CycleJournalBridge store")
    if state.status != CycleStatus.EXECUTING:
        raise RuntimeError("result ingestion requires cycle status EXECUTING")

    # Idempotency/duplicate check precedes scheduler eligibility: a repeated
    # result must be reported as a duplicate, not as an unrelated mismatch.
    evidence_report = evidence_validator.validate_result(result)
    snap = state.snapshot()
    payload = snap.checkpoint.state
    prior = payload.get("agent_results", [])
    if not isinstance(prior, list):
        return IngestionReport(False,result.task_id,result.agent_id,None,
                               ("cycle state agent_results field is invalid",),evidence_report,None,
                               "rejected due to malformed cycle state")
    if any(isinstance(item,dict) and item.get("task_id")==result.task_id for item in prior):
        return IngestionReport(False,result.task_id,result.agent_id,None,
                               ("duplicate task result already recorded",),evidence_report,snap.revision,
                               "rejected as duplicate; no mutation")

    descriptor = agents.get(result.agent_id)
    if descriptor is None:
        errors=("agent is not registered",)
    else:
        errors=validate_agent_result(result, expected_task_id=result.task_id,
                                    expected_agent_id=descriptor.agent_id,
                                    registered_agent=descriptor).errors
    snapshot=scheduler.snapshot()
    task=snapshot.get(result.task_id)
    if task is None or task.get("agent_id") != result.agent_id or task.get("status") not in {"ASSIGNED","RUNNING"}:
        errors=tuple(errors)+("result does not match an active scheduler assignment",)
    else:
        errors=tuple(errors)
    if errors:
        return IngestionReport(False,result.task_id,result.agent_id,None,tuple(errors),None,None,
                               "rejected before state/scheduler mutation")

    success=result.status.casefold() in {"ok","success","completed"}
    dispatch_prior=payload.get("dispatch_assignments",[])
    if not isinstance(dispatch_prior,list):
        return IngestionReport(False,result.task_id,result.agent_id,None,
                               ("cycle state dispatch_assignments field is invalid",),evidence_report,snap.revision,
                               "rejected due to malformed dispatch state")
    dispatch_updated=[]
    matched_dispatch=False
    for assignment in dispatch_prior:
        if isinstance(assignment,dict) and assignment.get("task_id")==result.task_id:
            if assignment.get("assignment_id")!=task.get("assignment_id") or assignment.get("agent_id")!=result.agent_id:
                return IngestionReport(False,result.task_id,result.agent_id,None,
                    ("dispatch record identity does not match scheduler assignment",),evidence_report,snap.revision,
                    "rejected before mutation")
            changed=dict(assignment); changed["status"]="SUCCEEDED" if success else "FAILED"
            dispatch_updated.append(changed); matched_dispatch=True
        else:
            dispatch_updated.append(assignment)
    if not matched_dispatch:
        return IngestionReport(False,result.task_id,result.agent_id,None,
            ("dispatch state record missing for task",),evidence_report,snap.revision,
            "rejected before mutation")
    entry={
        "task_id":result.task_id,"agent_id":result.agent_id,"status":result.status,
        "claims":[{"text":c.text,"evidence_refs":list(c.evidence_refs),"confidence":c.confidence}
                  for c in result.claims],
        "evidence_refs":list(result.evidence_refs),
        "assumptions":list(result.assumptions),"uncertainties":list(result.uncertainties),
        "errors":list(result.errors),"confidence":result.confidence,
        "evidence_validation":{"supported":evidence_report.supported_count,
                              "blocked":evidence_report.blocked_count,
                              "unverified":evidence_report.unverified_count},
    }
    cycle_id=snap.checkpoint.cycle_id
    if journal_bridge is not None:
        journal_bridge.store.append(cycle_id, "result_commit_prepared", {"task_id": result.task_id, "agent_id": result.agent_id, "execution_success": success})
    # Receipt first; if scheduler commit fails, attempt optimistic compensation.
    # This is explicitly best-effort and not a transaction across components.
    receipt_list=list(prior)+[entry]
    try:
        state.update_state({"agent_results":receipt_list,"dispatch_assignments":dispatch_updated},expected_revision=snap.revision)
    except Exception:
        # The prepare marker already exists in the journal. Close it explicitly
        # (no receipt, no scheduler change) so recovery does not report an
        # orphan open operation for an effect that never happened.
        if journal_bridge is not None:
            try:
                journal_bridge.store.append(cycle_id, "result_commit_aborted",
                    {"task_id": result.task_id, "agent_id": result.agent_id,
                     "compensation_succeeded": True})
            except Exception:
                pass
        raise
    try:
        # Scheduler success reflects protocol execution status, not truth/claim verification.
        scheduler_status=scheduler.finish(task["assignment_id"],success=success,
            outcome="accepted result; claims require separate verification")
    except Exception as exc:
        try:
            state.update_state({"agent_results":list(prior),"dispatch_assignments":list(dispatch_prior)},expected_revision=state.revision)
            reason="scheduler commit failed; receipt compensation succeeded"
            errors=(f"scheduler commit failed: {type(exc).__name__}",)
            revision=state.revision
        except Exception as compensation_exc:
            reason="scheduler commit and receipt compensation failed; integrity review required"
            errors=(f"scheduler commit failed: {type(exc).__name__}",
                    f"receipt compensation failed: {type(compensation_exc).__name__}")
            revision=state.revision
        if journal_bridge is not None:
            try:
                journal_bridge.store.append(cycle_id, "result_commit_aborted", {"task_id": result.task_id, "agent_id": result.agent_id, "compensation_succeeded": "succeeded" in reason})
            except Exception:
                reason += "; journal abort marker failed, integrity review required"
        return IngestionReport(False,result.task_id,result.agent_id,None,errors,evidence_report,revision,reason)
    if journal_bridge is not None:
        try:
            journal_bridge.store.append(cycle_id, "result_commit_committed", {"task_id": result.task_id, "agent_id": result.agent_id, "scheduler_status": scheduler_status.value})
        except Exception as journal_exc:
            return IngestionReport(False,result.task_id,result.agent_id,scheduler_status,(f"state and scheduler committed; journal confirmation failed: {type(journal_exc).__name__}",),evidence_report,state.revision,"result committed in memory; journal confirmation missing, reconciliation required")
    return IngestionReport(True,result.task_id,result.agent_id,scheduler_status,(),evidence_report,state.revision,"result accepted; evidence validation remains separate")
