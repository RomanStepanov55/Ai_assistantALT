import pytest
from brain.execution_barrier import evaluate_execution_barrier
from brain.contracts import CycleStatus
from brain.cognitive_state_manager import CognitiveStateManager
from brain.task_orchestrator import AgentScheduler, TaskSpec


def executing_state():
    s=CognitiveStateManager.create("c","goal")
    for x in (CycleStatus.UNDERSTANDING,CycleStatus.REASONING,CycleStatus.PLANNING,CycleStatus.DELEGATING,CycleStatus.EXECUTING):
        s.transition(x)
    return s


def test_barrier_waits_for_active_and_queued_tasks():
    state=executing_state(); scheduler=AgentScheduler()
    scheduler.add_tasks([TaskSpec("a","A"),TaskSpec("b","B")])
    scheduler.assign("a","agent")
    report=evaluate_execution_barrier(state,scheduler)
    assert not report.eligible_for_verification
    assert report.unfinished==("a","b")


def test_barrier_reports_terminal_failures_without_claiming_success():
    state=executing_state(); scheduler=AgentScheduler()
    scheduler.add_tasks([TaskSpec("a","A"),TaskSpec("b","B",dependencies=("a",))])
    a=scheduler.assign("a","agent")
    scheduler.finish(a.assignment_id,success=False)
    report=evaluate_execution_barrier(state,scheduler)
    assert report.eligible_for_verification
    assert report.failed==("a",)
    assert report.blocked_or_cancelled==("b",)


def test_empty_scheduler_not_eligible():
    report=evaluate_execution_barrier(executing_state(),AgentScheduler())
    assert not report.eligible_for_verification


def test_barrier_requires_execution_state():
    with pytest.raises(RuntimeError):
        evaluate_execution_barrier(CognitiveStateManager.create("c","g"),AgentScheduler())
