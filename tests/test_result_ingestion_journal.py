import pytest
from brain.result_ingestion import ingest_agent_result
from brain.contracts import AgentResult, CycleStatus
from brain.cognitive_state_manager import CognitiveStateManager
from brain.task_orchestrator import AgentScheduler, TaskSpec
from brain.agent_protocol import AgentRegistry, AgentDescriptor
from brain.evidence_validator import EvidenceValidator
from brain.evidence_store import EvidenceStore
from brain.cycle_journal_bridge import CycleJournalBridge
from brain.local_event_store import LocalEventStore

def setup(tmp_path):
    state=CognitiveStateManager.create("cycle-journal","goal")
    for target in [CycleStatus.UNDERSTANDING,CycleStatus.RETRIEVING,CycleStatus.REASONING,
                   CycleStatus.PLANNING,CycleStatus.DELEGATING,CycleStatus.EXECUTING]:
        state.transition(target)
    scheduler=AgentScheduler()
    scheduler.add_tasks([TaskSpec("task","task")])
    a=scheduler.assign("task","agent"); scheduler.start(a.assignment_id)
    state.update_state({"dispatch_assignments":[{"task_id":"task","agent_id":"agent",
        "assignment_id":a.assignment_id,"status":"RUNNING"}]})
    agents=AgentRegistry(); agents.register(AgentDescriptor("agent","worker",("work",)))
    validator=EvidenceValidator(EvidenceStore())
    store=LocalEventStore(str(tmp_path/"events.sqlite"))
    return state,scheduler,agents,validator,CycleJournalBridge(store),store

def test_journal_records_prepared_and_committed(tmp_path):
    state,scheduler,agents,validator,bridge,store=setup(tmp_path)
    r=AgentResult(task_id="task",agent_id="agent",status="success")
    report=ingest_agent_result(r,state=state,scheduler=scheduler,agents=agents,
                               evidence_validator=validator,journal_bridge=bridge)
    assert report.accepted
    ev=store.events(cycle_id="cycle-journal")
    assert [e["event_type"] for e in ev]==["result_commit_prepared","result_commit_committed"]
    store.verify(); store.close()

def test_journal_prepare_failure_prevents_mutation(tmp_path):
    state,scheduler,agents,validator,bridge,store=setup(tmp_path)
    bridge.store.append=lambda *a,**k: (_ for _ in ()).throw(RuntimeError("disk failure"))
    r=AgentResult(task_id="task",agent_id="agent",status="success")
    with pytest.raises(RuntimeError):
        ingest_agent_result(r,state=state,scheduler=scheduler,agents=agents,
                            evidence_validator=validator,journal_bridge=bridge)
    assert state.snapshot().checkpoint.state.get("agent_results",[])==[]
    assert scheduler.snapshot()["task"]["status"]=="RUNNING"
    store.close()
