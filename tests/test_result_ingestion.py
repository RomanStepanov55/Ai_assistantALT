import pytest
from brain.agent_protocol import AgentDescriptor,AgentRegistry
from brain.contracts import AgentResult,Claim,CycleStatus,EvidenceRecord,EvidenceStatus
from brain.cognitive_state_manager import CognitiveStateManager
from brain.evidence_store import EvidenceStore
from brain.evidence_validator import EvidenceValidator
from brain.task_orchestrator import AgentScheduler,TaskSpec
from brain.result_ingestion import ingest_agent_result


def setup():
    state=CognitiveStateManager.create("c","goal")
    for step in (CycleStatus.UNDERSTANDING,CycleStatus.REASONING,CycleStatus.PLANNING,CycleStatus.DELEGATING,CycleStatus.EXECUTING):
        state.transition(step)
    agents=AgentRegistry();agents.register(AgentDescriptor("a","analyst",("x",)))
    scheduler=AgentScheduler(); task=TaskSpec("t","task",required_capabilities=("x",))
    scheduler.add_tasks([task]);assignment=scheduler.assign("t","a",capabilities=("x",))
    scheduler.start(assignment.assignment_id)
    state.update_state({"dispatch_assignments":[{"task_id":"t","agent_id":"a","assignment_id":assignment.assignment_id,"status":"RUNNING"}]})
    evidence=EvidenceStore(); evidence.add(EvidenceRecord("e","local",EvidenceStatus.SUPPORTED))
    return state,agents,scheduler,EvidenceValidator(evidence)


def test_ingestion_records_result_and_finishes_task():
    state,agents,scheduler,validator=setup()
    result=AgentResult("a","t","success",claims=[Claim("claim",["e"])])
    report=ingest_agent_result(result,state=state,scheduler=scheduler,agents=agents,evidence_validator=validator)
    assert report.accepted and report.evidence_report.supported_count==1
    assert scheduler.status("t")==report.scheduler_status
    snap=state.snapshot().checkpoint.state
    assert snap["agent_results"][0]["task_id"]=="t"
    assert snap["dispatch_assignments"][0]["status"]=="SUCCEEDED"


def test_reject_mismatch_without_mutation():
    state,agents,scheduler,validator=setup()
    result=AgentResult("wrong","t","success")
    before=state.snapshot().checkpoint.state.copy()
    report=ingest_agent_result(result,state=state,scheduler=scheduler,agents=agents,evidence_validator=validator)
    assert not report.accepted
    assert scheduler.status("t").value=="RUNNING"
    assert state.snapshot().checkpoint.state==before


def test_requires_execution_phase():
    state,agents,scheduler,validator=setup()
    state.transition(CycleStatus.VERIFYING)
    with pytest.raises(RuntimeError,match="EXECUTING"):
        ingest_agent_result(AgentResult("a","t","success"),state=state,scheduler=scheduler,agents=agents,evidence_validator=validator)


def test_claim_without_evidence_remains_unverified():
    state,agents,scheduler,validator=setup()
    result=AgentResult("a","t","success",claims=[Claim("unsubstantiated")])
    report=ingest_agent_result(result,state=state,scheduler=scheduler,agents=agents,evidence_validator=validator)
    assert report.accepted and report.evidence_report.unverified_count==1

def test_duplicate_result_rejected_without_mutation():
    state,agents,scheduler,validator=setup()
    first=AgentResult("a","t","success",claims=[Claim("claim",["e"])])
    accepted=ingest_agent_result(first,state=state,scheduler=scheduler,agents=agents,evidence_validator=validator)
    assert accepted.accepted
    before=state.snapshot()
    second=AgentResult("a","t","success",claims=[Claim("second claim")])
    rejected=ingest_agent_result(second,state=state,scheduler=scheduler,agents=agents,evidence_validator=validator)
    assert not rejected.accepted
    assert "duplicate task result already recorded" in rejected.validation_errors
    assert state.snapshot().revision==before.revision
    assert state.snapshot().checkpoint.state==before.checkpoint.state
