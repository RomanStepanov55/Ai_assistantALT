import pytest
from brain.reflection_entry import enter_reflection
from brain.contracts import CycleStatus, EvidenceRecord, EvidenceStatus
from brain.cognitive_state_manager import CognitiveStateManager
from brain.evidence_store import EvidenceStore


def verifying():
    state=CognitiveStateManager.create("c","goal")
    for status in (CycleStatus.UNDERSTANDING,CycleStatus.REASONING,CycleStatus.PLANNING,
                   CycleStatus.DELEGATING,CycleStatus.EXECUTING,CycleStatus.VERIFYING):
        state.transition(status)
    state.update_state({"agent_results":[{"task_id":"t","agent_id":"a","status":"success",
        "claims":[],"evidence_refs":[],"assumptions":[],"uncertainties":[],"errors":[],"confidence":None}]})
    return state


def test_reflection_entry_records_pass_and_transition():
    state=verifying(); evidence=EvidenceStore()
    evidence.add(EvidenceRecord("e","source",EvidenceStatus.SUPPORTED))
    report=enter_reflection(state,evidence,[{"id":"c1","description":"criterion",
        "evidence_refs":["e"],"agent_result_ids":["t"]}])
    assert report.entered and state.status==CycleStatus.REFLECTING
    summary=state.snapshot().checkpoint.state["verification_summary"]
    assert summary["verification_complete"] and summary["unresolved_criteria"]==[]


def test_reflection_entry_records_unresolved_without_claiming_pass():
    state=verifying(); evidence=EvidenceStore()
    report=enter_reflection(state,evidence,[{"id":"c1","description":"criterion",
        "evidence_refs":["missing"],"agent_result_ids":["t"]}])
    assert report.entered and state.status==CycleStatus.REFLECTING
    summary=state.snapshot().checkpoint.state["verification_summary"]
    assert not summary["verification_complete"] and summary["unresolved_criteria"]==["c1"]


def test_reflection_entry_requires_verifying():
    state=CognitiveStateManager.create("c","goal")
    with pytest.raises(RuntimeError,match="VERIFYING"):
        enter_reflection(state,EvidenceStore(),[])


def test_reflection_entry_revision_conflict():
    state=verifying()
    with pytest.raises(RuntimeError,match="revision conflict"):
        enter_reflection(state,EvidenceStore(),[],expected_revision=state.revision+1)
