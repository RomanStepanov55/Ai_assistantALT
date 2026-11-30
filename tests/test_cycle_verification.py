import pytest
from brain.cycle_verification import evaluate_cycle_criteria
from brain.contracts import CycleStatus,EvidenceRecord,EvidenceStatus
from brain.cognitive_state_manager import CognitiveStateManager
from brain.evidence_store import EvidenceStore


def verifying():
 s=CognitiveStateManager.create("c","goal")
 for x in (CycleStatus.UNDERSTANDING,CycleStatus.REASONING,CycleStatus.PLANNING,CycleStatus.DELEGATING,CycleStatus.EXECUTING,CycleStatus.VERIFYING):
  s.transition(x)
 s.update_state({"agent_results":[{"task_id":"t","agent_id":"a","status":"success","claims":[{"text":"claim","evidence_refs":["e"],"confidence":0.8}],"evidence_refs":["e"],"assumptions":[],"uncertainties":[],"errors":[],"confidence":0.8}]})
 return s


def test_cycle_criteria_supported():
 s=verifying();e=EvidenceStore();e.add(EvidenceRecord("e","source",EvidenceStatus.SUPPORTED))
 report=evaluate_cycle_criteria(s,e,[{"id":"c1","description":"check claim","evidence_refs":["e"],"agent_result_ids":["t"]}])
 assert report.evaluated and report.completion.complete


def test_cycle_criteria_unverified_evidence():
 s=verifying();e=EvidenceStore();e.add(EvidenceRecord("e","source",EvidenceStatus.UNVERIFIED))
 report=evaluate_cycle_criteria(s,e,[{"id":"c1","description":"check claim","evidence_refs":["e"],"agent_result_ids":["t"]}])
 assert report.evaluated and not report.completion.complete


def test_requires_verifying():
 s=CognitiveStateManager.create("c","goal")
 with pytest.raises(RuntimeError,match="VERIFYING"):
  evaluate_cycle_criteria(s,EvidenceStore(),[])


def test_malformed_ingested_results_refused():
 s=verifying();s.update_state({"agent_results":[{"broken":True}]})
 report=evaluate_cycle_criteria(s,EvidenceStore(),[])
 assert not report.evaluated and report.result_errors
