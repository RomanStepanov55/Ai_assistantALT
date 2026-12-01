from types import SimpleNamespace
import pytest
from brain.result_ingestion import ingest_agent_result
from brain.contracts import AgentResult, CycleStatus
from brain.cognitive_state_manager import CognitiveStateManager
from brain.task_orchestrator import AgentScheduler, TaskSpec
from brain.agent_protocol import AgentRegistry, AgentDescriptor
from brain.evidence_validator import EvidenceValidator
from brain.evidence_store import EvidenceStore


def make_components():
    state=CognitiveStateManager.create("c","goal")
    # Legal lifecycle path to EXECUTING
    for target in [CycleStatus.UNDERSTANDING,CycleStatus.RETRIEVING,CycleStatus.REASONING,
                   CycleStatus.PLANNING,CycleStatus.DELEGATING,CycleStatus.EXECUTING]:
        state.transition(target)
    scheduler=AgentScheduler()
    scheduler.add_tasks([TaskSpec("t","task")])
    assignment=scheduler.assign("t","agent")
    scheduler.start(assignment.assignment_id)
    state.update_state({"dispatch_assignments":[{"task_id":"t","agent_id":"agent","assignment_id":assignment.assignment_id,"status":"RUNNING"}]})
    agents=AgentRegistry()
    agents.register(AgentDescriptor("agent","worker",("work",)))
    validator=EvidenceValidator(EvidenceStore())
    return state,scheduler,agents,validator,assignment


def test_compensation_if_scheduler_finish_fails():
    state,scheduler,agents,validator,assignment=make_components()
    original=scheduler.finish
    def fail(*args,**kwargs): raise RuntimeError("forced")
    scheduler.finish=fail
    result=AgentResult(task_id="t",agent_id="agent",status="success")
    report=ingest_agent_result(result,state=state,scheduler=scheduler,agents=agents,evidence_validator=validator)
    assert not report.accepted
    assert "compensation succeeded" in report.reason
    snap=state.snapshot().checkpoint.state
    assert snap.get("agent_results")==[]
    assert snap["dispatch_assignments"][0]["status"]=="RUNNING"
    scheduler.finish=original


def test_compensation_failure_is_explicit():
    state,scheduler,agents,validator,assignment=make_components()
    scheduler.finish=lambda *args,**kwargs: (_ for _ in ()).throw(RuntimeError("forced"))
    original=state.update_state
    calls={"n":0}
    def fail_compensation(*args,**kwargs):
        calls["n"]+=1
        if calls["n"]==2:
            raise RuntimeError("forced compensation failure")
        return original(*args,**kwargs)
    state.update_state=fail_compensation
    result=AgentResult(task_id="t",agent_id="agent",status="success")
    report=ingest_agent_result(result,state=state,scheduler=scheduler,agents=agents,evidence_validator=validator)
    assert calls["n"]==2
    assert not report.accepted
    assert "integrity review required" in report.reason
    snap=state.snapshot().checkpoint.state
    assert len(snap["agent_results"])==1
    # The receipt was written before scheduler finalization, so the surviving
    # partial commit carries the receipt-derived execution status. The point of
    # this test is that compensation failure leaves an inconsistent commit that
    # requires review, not that the scheduler outcome was achieved.
    assert snap["dispatch_assignments"][0]["status"]=="SUCCEEDED"
    state.update_state=original
