import pytest
from brain.cycle_task_flow import CycleTaskFlow
from brain.cognitive_state_manager import CognitiveStateManager
from brain.contracts import CycleStatus
from brain.agent_protocol import AgentDescriptor,AgentRegistry
from brain.coordinator_registry import CoordinatorDescriptor,CoordinatorRegistry
from brain.task_orchestrator import AgentScheduler,TaskSpec
from brain.cycle_kernel import CycleKernel


def prepared():
    s=CognitiveStateManager.create("c","goal")
    s.transition(CycleStatus.UNDERSTANDING);s.transition(CycleStatus.REASONING)
    s.transition(CycleStatus.PLANNING)
    sched=AgentScheduler(max_parallel=2)
    agents=AgentRegistry();agents.register(AgentDescriptor("a","researcher",("research",)))
    coords=CoordinatorRegistry();coords.register(CoordinatorDescriptor("r","research",("research",)))
    return s,sched,agents,coords


def test_task_flow_register_dispatch_start():
    s,sched,agents,coords=prepared()
    flow=CycleTaskFlow(s,sched,coords,agents)
    flow.add_tasks([TaskSpec("t","task",required_capabilities=("research",))])
    s.transition(CycleStatus.DELEGATING)
    dispatched,rejected=flow.dispatch_ready()
    assert len(dispatched)==1 and not rejected
    started=flow.start_reserved()
    assert len(started)==1 and s.status==CycleStatus.EXECUTING
    assert sched.status("t").value=="RUNNING"
    dispatch=s.checkpoint.state["dispatch_assignments"]
    assert dispatch[0]["status"]=="RUNNING"
    assert started[0].assignment_id in s.checkpoint.state["execution_started_assignment_ids"]


def test_registration_requires_planning():
    s,sched,agents,coords=prepared()
    s.transition(CycleStatus.DELEGATING)
    with pytest.raises(RuntimeError):
        CycleTaskFlow(s,sched,coords,agents).add_tasks([TaskSpec("t","task")])


def test_task_flow_uses_injected_kernel_for_execution_transition():
    s,sched,agents,coords=prepared()
    class SpyKernel(CycleKernel):
        def __init__(self,state):
            super().__init__(state)
            self.transition_targets=[]
        def transition(self,target,**kwargs):
            self.transition_targets.append(target)
            return super().transition(target,**kwargs)
    kernel=SpyKernel(s)
    flow=CycleTaskFlow(s,sched,coords,agents,kernel=kernel)
    flow.add_tasks([TaskSpec("t","task",required_capabilities=("research",))])
    s.transition(CycleStatus.DELEGATING)
    dispatched,rejected=flow.dispatch_ready()
    assert len(dispatched)==1 and not rejected
    flow.start_reserved()
    assert kernel.transition_targets==[CycleStatus.EXECUTING]
    assert s.status==CycleStatus.EXECUTING


def test_task_flow_rejects_kernel_with_different_state():
    s,sched,agents,coords=prepared()
    other=CognitiveStateManager.create("other","goal")
    with pytest.raises(ValueError):
        CycleTaskFlow(s,sched,coords,agents,kernel=CycleKernel(other))
