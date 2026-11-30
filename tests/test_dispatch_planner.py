import pytest
from brain.agent_protocol import AgentDescriptor, AgentRegistry
from brain.coordinator_registry import CoordinatorDescriptor, CoordinatorRegistry
from brain.task_orchestrator import AgentScheduler, TaskSpec
from brain.budget_manager import BudgetManager, BudgetLimits
from brain.dispatch_planner import plan_dispatch


def setup():
    c=CoordinatorRegistry()
    c.register(CoordinatorDescriptor("reasoning","reason",("analyse",)))
    a=AgentRegistry()
    a.register(AgentDescriptor("agent-b","analyst",("analyse",)))
    a.register(AgentDescriptor("agent-a","analyst",("analyse",)))
    s=AgentScheduler(max_parallel=2)
    return c,a,s


def test_plan_dispatch_routes_and_reserves_deterministically():
    c,a,s=setup()
    task=TaskSpec("t","analyse",required_capabilities=("analyse",))
    s.add_tasks([task])
    result=plan_dispatch(task,coordinators=c,agents=a,scheduler=s)
    assert result.reserved and result.agent_id=="agent-a"
    assert result.assignment.task_id=="t"
    assert s.status("t").value=="ASSIGNED"


def test_no_coordinator_does_not_assign():
    c=CoordinatorRegistry();a=AgentRegistry();s=AgentScheduler()
    task=TaskSpec("t","task",required_capabilities=("x",))
    s.add_tasks([task])
    result=plan_dispatch(task,coordinators=c,agents=a,scheduler=s)
    assert not result.reserved and result.route.coordinator_id is None


def test_no_agent_does_not_assign():
    c=CoordinatorRegistry();c.register(CoordinatorDescriptor("c","x",("x",)))
    a=AgentRegistry();s=AgentScheduler()
    task=TaskSpec("t","task",required_capabilities=("x",))
    s.add_tasks([task])
    result=plan_dispatch(task,coordinators=c,agents=a,scheduler=s)
    assert not result.reserved and "no enabled agent" in result.reason


def test_budget_rejection_keeps_task_unassigned():
    c,a,_=setup()
    s=AgentScheduler(budget=BudgetManager(BudgetLimits(max_steps=0,max_calls=0)))
    s.add_tasks([TaskSpec("t","analyse",required_capabilities=("analyse",))])
    result=plan_dispatch(TaskSpec("t","analyse",required_capabilities=("analyse",)),coordinators=c,agents=a,scheduler=s)
    assert not result.reserved and "budget exhausted" in result.reason
    assert s.status("t").value=="QUEUED"


def test_invalid_inputs_rejected():
    with pytest.raises(TypeError):
        plan_dispatch("not-task",coordinators=CoordinatorRegistry(),agents=AgentRegistry(),scheduler=AgentScheduler())
