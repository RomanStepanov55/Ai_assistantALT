import pytest
from brain.agent_protocol import AgentDescriptor, AgentRegistry
from brain.coordinator_registry import CoordinatorDescriptor, CoordinatorRegistry
from brain.task_orchestrator import AgentScheduler, TaskSpec
from brain.cognitive_state_manager import CognitiveStateManager
from brain.contracts import CycleStatus
from brain.cycle_dispatch import dispatch_into_cycle


def setup(status=CycleStatus.DELEGATING):
    state=CognitiveStateManager.create("cycle","goal")
    state.transition(CycleStatus.UNDERSTANDING)
    state.transition(CycleStatus.REASONING)
    state.transition(CycleStatus.PLANNING)
    state.transition(CycleStatus.DELEGATING)
    c=CoordinatorRegistry(); c.register(CoordinatorDescriptor("coord","domain",("analyze",)))
    a=AgentRegistry(); a.register(AgentDescriptor("agent","analyst",("analyze",)))
    s=AgentScheduler()
    task=TaskSpec("task","analysis",required_capabilities=("analyze",))
    s.add_tasks([task])
    return state,c,a,s,task


def test_dispatch_reservation_recorded_in_cycle_state():
    state,c,a,s,t=setup()
    result=dispatch_into_cycle(t,state=state,coordinators=c,agents=a,scheduler=s)
    assert result.reserved and result.recorded
    entry=state.snapshot().checkpoint.state["dispatch_assignments"][0]
    assert entry["task_id"]=="task" and entry["agent_id"]=="agent"
    assert s.status("task")==result.plan.assignment.status


def test_dispatch_allowed_in_executing_for_a_ready_task():
    state,c,a,s,t=setup()
    state.transition(CycleStatus.EXECUTING)
    result=dispatch_into_cycle(t,state=state,coordinators=c,agents=a,scheduler=s)
    assert result.reserved and result.recorded
    entry=state.snapshot().checkpoint.state["dispatch_assignments"][0]
    assert entry["task_id"]=="task" and entry["status"]=="ASSIGNED"


def test_dispatch_rejected_before_delegating():
    state,c,a,s,t=setup()
    state=CognitiveStateManager.create("cycle","goal")
    state.transition(CycleStatus.UNDERSTANDING)
    state.transition(CycleStatus.REASONING)
    state.transition(CycleStatus.PLANNING)
    before=state.snapshot()
    with pytest.raises(RuntimeError,match="DELEGATING or EXECUTING"):
        dispatch_into_cycle(t,state=state,coordinators=c,agents=a,scheduler=s)
    assert state.snapshot().revision==before.revision
    assert s.status("task").value=="QUEUED"


def test_dispatch_rejected_after_execution():
    state,c,a,s,t=setup()
    state.transition(CycleStatus.EXECUTING)
    state.transition(CycleStatus.VERIFYING)
    with pytest.raises(RuntimeError,match="DELEGATING or EXECUTING"):
        dispatch_into_cycle(t,state=state,coordinators=c,agents=a,scheduler=s)


def test_dependent_task_is_not_reserved_before_its_dependency_succeeds():
    state,c,a,s,_=setup()
    dependent=TaskSpec("dependent","downstream",dependencies=("task",),
                       required_capabilities=("analyze",))
    s.add_tasks([dependent])
    first=dispatch_into_cycle(TaskSpec("task","analysis",
        required_capabilities=("analyze",)),state=state,coordinators=c,agents=a,scheduler=s)
    assert first.reserved
    before=state.snapshot()
    blocked=dispatch_into_cycle(dependent,state=state,coordinators=c,agents=a,scheduler=s)
    assert not blocked.reserved
    assert "dependencies are not satisfied" in blocked.plan.reason
    assert state.snapshot().revision==before.revision
    assert s.status("dependent").value=="QUEUED"


def test_failed_routing_does_not_change_state():
    state,c,a,s,t=setup()
    empty=CoordinatorRegistry()
    before=state.snapshot()
    result=dispatch_into_cycle(t,state=state,coordinators=empty,agents=a,scheduler=s)
    assert not result.reserved
    assert state.snapshot().revision==before.revision
    assert "dispatch_assignments" not in state.snapshot().checkpoint.state
