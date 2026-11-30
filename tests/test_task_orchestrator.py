import pytest
from brain.task_orchestrator import AgentScheduler, TaskSpec, TaskStatus, SchedulerError
from brain.budget_manager import BudgetManager, BudgetLimits, BudgetExceeded


def test_ready_order_and_capability_match():
    s=AgentScheduler(max_parallel=2)
    s.add_tasks([TaskSpec("a","A",priority=1),TaskSpec("b","B",required_capabilities=("x",),priority=3)])
    assert [t.task_id for t in s.ready_tasks(capabilities=("x",))]==["b","a"]
    assert [t.task_id for t in s.ready_tasks()]==["a"]


def test_dependency_gate_and_success_unlock():
    s=AgentScheduler(max_parallel=1)
    s.add_tasks([TaskSpec("a","A"),TaskSpec("b","B",dependencies=("a",))])
    with pytest.raises(SchedulerError): s.assign("b","agent")
    a=s.assign("a","agent")
    s.start(a.assignment_id)
    s.finish(a.assignment_id,success=True)
    assert [t.task_id for t in s.ready_tasks()]==["b"]


def test_failed_dependency_blocks_downstream():
    s=AgentScheduler()
    s.add_tasks([TaskSpec("a","A"),TaskSpec("b","B",dependencies=("a",))])
    a=s.assign("a","agent")
    s.finish(a.assignment_id,success=False)
    assert s.status("b")==TaskStatus.BLOCKED


def test_cycle_and_missing_dependency_rejected():
    s=AgentScheduler()
    with pytest.raises(SchedulerError): s.add_tasks([TaskSpec("a","A",dependencies=("missing",))])
    with pytest.raises(SchedulerError): s.add_tasks([TaskSpec("a","A",dependencies=("b",)),TaskSpec("b","B",dependencies=("a",))])


def test_duplicate_ids_and_assignment_prevented():
    s=AgentScheduler()
    s.add_tasks([TaskSpec("a","A")])
    with pytest.raises(SchedulerError): s.add_tasks([TaskSpec("a","again")])
    a=s.assign("a","agent")
    with pytest.raises(SchedulerError): s.assign("a","agent2")
    with pytest.raises(SchedulerError): s.start(a.assignment_id+"-wrong")


def test_parallel_limit_and_slots_release():
    s=AgentScheduler(max_parallel=1)
    s.add_tasks([TaskSpec("a","A"),TaskSpec("b","B")])
    a=s.assign("a","one")
    with pytest.raises(SchedulerError): s.assign("b","two")
    s.finish(a.assignment_id,success=True)
    b=s.assign("b","two")
    assert b.task_id=="b"


def test_budget_boundary():
    budget=BudgetManager(BudgetLimits(max_steps=1,max_retries=0,max_calls=1,max_tokens=10))
    s=AgentScheduler(budget=budget)
    s.add_tasks([TaskSpec("a","A"),TaskSpec("b","B")])
    s.assign("a","agent")
    with pytest.raises(BudgetExceeded): s.assign("b","agent")


def test_cancel_blocks_dependents():
    s=AgentScheduler()
    s.add_tasks([TaskSpec("a","A"),TaskSpec("b","B",dependencies=("a",))])
    s.cancel("a")
    assert s.status("b")==TaskStatus.BLOCKED


def test_parallel_range_validation():
    for value in (0,6,True):
        with pytest.raises(ValueError): AgentScheduler(max_parallel=value)
