import pytest
from brain.verification_entry import enter_verification
from brain.contracts import CycleStatus
from brain.cognitive_state_manager import CognitiveStateManager
from brain.task_orchestrator import AgentScheduler,TaskSpec


def executing():
 s=CognitiveStateManager.create("c","goal")
 for x in (CycleStatus.UNDERSTANDING,CycleStatus.REASONING,CycleStatus.PLANNING,CycleStatus.DELEGATING,CycleStatus.EXECUTING):
  s.transition(x)
 return s


def test_entry_transitions_when_tasks_terminal():
 state=executing();sched=AgentScheduler();sched.add_tasks([TaskSpec("a","A")])
 assignment=sched.assign("a","agent");sched.finish(assignment.assignment_id,success=True)
 report=enter_verification(state,sched)
 assert report.entered and state.status==CycleStatus.VERIFYING
 assert "unverified" in report.reason


def test_entry_rejects_unfinished():
 state=executing();sched=AgentScheduler();sched.add_tasks([TaskSpec("a","A")]);sched.assign("a","agent")
 report=enter_verification(state,sched)
 assert not report.entered and state.status==CycleStatus.EXECUTING


def test_entry_rejects_empty_task_set():
 state=executing()
 assert not enter_verification(state,AgentScheduler()).entered


def test_entry_revision_conflict():
 state=executing();sched=AgentScheduler();sched.add_tasks([TaskSpec("a","A")])
 assignment=sched.assign("a","agent");sched.finish(assignment.assignment_id,success=True)
 with pytest.raises(RuntimeError,match="revision conflict"):
  enter_verification(state,sched,expected_revision=state.revision+1)
