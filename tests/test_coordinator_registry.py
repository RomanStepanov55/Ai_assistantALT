import pytest
from brain.coordinator_registry import CoordinatorDescriptor, CoordinatorRegistry
from brain.task_orchestrator import TaskSpec


def test_route_capability_superset_and_priority():
    r=CoordinatorRegistry()
    r.register(CoordinatorDescriptor("low","research",("search",),priority=1))
    r.register(CoordinatorDescriptor("high","research",("search","summarize"),priority=4))
    t=TaskSpec("t","task",required_capabilities=("search",))
    assert r.route(t).coordinator_id == "high"


def test_tie_break_is_id_and_disabled_ignored():
    r=CoordinatorRegistry()
    r.register(CoordinatorDescriptor("b","x",("a",),priority=1))
    r.register(CoordinatorDescriptor("a","x",("a",),priority=1))
    r.register(CoordinatorDescriptor("disabled","x",("a",),enabled=False,priority=99))
    assert r.route(TaskSpec("t","task",required_capabilities=("a",))).coordinator_id == "a"


def test_missing_capability_returns_explicit_no_route():
    r=CoordinatorRegistry()
    r.register(CoordinatorDescriptor("c","x",("a",)))
    decision=r.route(TaskSpec("t","task",required_capabilities=("b",)))
    assert decision.coordinator_id is None
    assert "no enabled coordinator" in decision.reason


def test_empty_requirements_routes_by_priority():
    r=CoordinatorRegistry()
    r.register(CoordinatorDescriptor("c","x",(),priority=0))
    assert r.route(TaskSpec("t","task")).coordinator_id == "c"


def test_reject_duplicate_and_bad_descriptor():
    r=CoordinatorRegistry()
    r.register(CoordinatorDescriptor("c","x",("a",)))
    with pytest.raises(ValueError): r.register(CoordinatorDescriptor("c","x",("a",)))
    with pytest.raises(ValueError): CoordinatorDescriptor(" ","x")
    with pytest.raises(ValueError): CoordinatorDescriptor("c","x",(" ",))
