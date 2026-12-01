import pytest
from brain.completion_entry import complete_cycle
from brain.cognitive_state_manager import CognitiveStateManager
from brain.contracts import CycleStatus


def reflecting(summary):
    state=CognitiveStateManager.create("c","goal")
    for s in (CycleStatus.UNDERSTANDING,CycleStatus.REASONING,CycleStatus.PLANNING,
              CycleStatus.DELEGATING,CycleStatus.EXECUTING,CycleStatus.VERIFYING,
              CycleStatus.REFLECTING):
        state.transition(s)
    state.update_state({"verification_summary":summary})
    return state


def passed():
    return {"verification_complete":True,"unresolved_criteria":[],
            "criteria_results":[{"criterion_id":"c1","met":True,"reason":"ok","evidence_refs":["e"]}]}


def test_complete_only_when_summary_fully_passed():
    s=reflecting(passed())
    r=complete_cycle(s)
    assert r.completed and s.status==CycleStatus.COMPLETED


def test_unresolved_summary_refuses_completion():
    s=reflecting({"verification_complete":False,"unresolved_criteria":["c1"],
                  "criteria_results":[{"criterion_id":"c1","met":False}]})
    r=complete_cycle(s)
    assert not r.completed and s.status==CycleStatus.REFLECTING


def test_malformed_summary_refuses_completion():
    s=reflecting({"verification_complete":True,"unresolved_criteria":[],"criteria_results":[]})
    r=complete_cycle(s)
    assert not r.completed and s.status==CycleStatus.REFLECTING


def test_completion_requires_reflecting():
    s=CognitiveStateManager.create("c","goal")
    with pytest.raises(RuntimeError,match="REFLECTING"):
        complete_cycle(s)


def test_revision_conflict():
    s=reflecting(passed())
    with pytest.raises(RuntimeError,match="revision conflict"):
        complete_cycle(s,expected_revision=s.revision+1)

 

def test_duplicate_criterion_ids_refuse_completion():
    summary=passed()
    summary["criteria_results"].append({"criterion_id":"c1","met":True,"reason":"ok","evidence_refs":[]})
    s=reflecting(summary)
    r=complete_cycle(s)
    assert not r.completed and s.status==CycleStatus.REFLECTING


def test_malformed_criterion_fields_refuse_completion():
    summary=passed()
    summary["criteria_results"][0]["evidence_refs"]="e"
    s=reflecting(summary)
    r=complete_cycle(s)
    assert not r.completed and s.status==CycleStatus.REFLECTING


def test_missing_criterion_id_refuses_completion():
    summary=passed()
    summary["criteria_results"][0].pop("criterion_id")
    s=reflecting(summary)
    r=complete_cycle(s)
    assert not r.completed and s.status==CycleStatus.REFLECTING
