import pytest
from brain.task_scheduler import TaskSpec, TaskScheduler, TaskStatus


def test_dependency_ready_and_order():
    s=TaskScheduler([TaskSpec("a","A",priority=1),TaskSpec("b","B",dependencies=("a",))],max_slots=2)
    assert [t.task_id for t in s.ready_tasks()] == ["a"]
    a=s.assign("agent",[])
    s.start("a"); s.finish("a",success=True)
    assert [t.task_id for t in s.ready_tasks()] == ["b"]


def test_priority_capability_and_slot_bound():
    s=TaskScheduler([TaskSpec("low","low"),TaskSpec("high","high",priority=2,required_capabilities=("research",))],max_slots=1)
    assert s.assign("a",[]) is None
    x=s.assign("a",["research"])
    assert x.task_id=="high"
    assert s.assign("b",[]) is None
    s.start("high"); s.finish("high",success=True)
    assert s.assign("b",[]).task_id=="low"


def test_duplicate_ids_unknown_dependency_and_cycles():
    with pytest.raises(ValueError): TaskScheduler([TaskSpec("a","a"),TaskSpec("a","dup")])
    with pytest.raises(ValueError): TaskScheduler([TaskSpec("a","a",dependencies=("x",))])
    with pytest.raises(ValueError): TaskScheduler([TaskSpec("a","a",dependencies=("b",)),TaskSpec("b","b",dependencies=("a",))])


def test_failure_blocks_descendants():
    s=TaskScheduler([TaskSpec("a","a"),TaskSpec("b","b",dependencies=("a",)),TaskSpec("c","c",dependencies=("b",))])
    s.assign("agent",[]); s.start("a"); s.finish("a",success=False)
    assert s.status["b"]==TaskStatus.BLOCKED
    assert s.status["c"]==TaskStatus.BLOCKED


def test_cancel_blocks_dependents():
    s=TaskScheduler([TaskSpec("a","a"),TaskSpec("b","b",dependencies=("a",))])
    assert s.cancel("a")
    assert s.status["b"]==TaskStatus.BLOCKED


def test_budget_assignment_boundary():
    from brain.budget_manager import BudgetManager, BudgetLimits, BudgetExceeded
    b=BudgetManager(BudgetLimits(max_steps=1,max_calls=1))
    s=TaskScheduler([TaskSpec("a","a"),TaskSpec("b","b")],max_slots=2,budget=b)
    s.assign("agent",[])
    with pytest.raises(BudgetExceeded): s.assign("agent",[])


def test_invalid_capability_container():
    s=TaskScheduler([TaskSpec("a","a")])
    with pytest.raises(ValueError): s.assign("agent","not-a-list")
