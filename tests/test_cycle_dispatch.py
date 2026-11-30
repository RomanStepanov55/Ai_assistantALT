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


def test_requires_delegating_phase():
    state,c,a,s,t=setup()
    state.transition(CycleStatus.EXECUTING)
    with pytest.raises(RuntimeError,match="DELEGATING"):
        dispatch_into_cycle(t,state=state,coordinators=c,agents=a,scheduler=s)


def test_failed_routing_does_not_change_state():
    state,c,a,s,t=setup()
    empty=CoordinatorRegistry()
    before=state.snapshot()
    result=dispatch_into_cycle(t,state=state,coordinators=empty,agents=a,scheduler=s)
    assert not result.reserved
    assert state.snapshot().revision==before.revision
    assert "dispatch_assignments" not in state.snapshot().checkpoint.state
