"""Execution barrier: determine whether scheduled work is quiescent before verification.

This is an eligibility check only. It never advances lifecycle or asserts truth.
"""
from dataclasses import dataclass
from .contracts import CycleStatus
from .cognitive_state_manager import CognitiveStateManager
from .task_orchestrator import AgentScheduler


@dataclass(frozen=True)
class ExecutionBarrierReport:
    eligible_for_verification: bool
    unfinished: tuple
    failed: tuple
    succeeded: tuple
    blocked_or_cancelled: tuple
    reason: str


_TERMINAL = {"SUCCEEDED", "FAILED", "BLOCKED", "CANCELLED"}


def evaluate_execution_barrier(state: CognitiveStateManager, scheduler: AgentScheduler) -> ExecutionBarrierReport:
    if not isinstance(state, CognitiveStateManager):
        raise TypeError("state must be CognitiveStateManager")
    if not isinstance(scheduler, AgentScheduler):
        raise TypeError("scheduler must be AgentScheduler")
    if state.status != CycleStatus.EXECUTING:
        raise RuntimeError("execution barrier requires cycle status EXECUTING")
    snapshot = scheduler.snapshot()
    unfinished = tuple(tid for tid, task in snapshot.items() if task["status"] not in _TERMINAL)
    failed = tuple(tid for tid, task in snapshot.items() if task["status"] == "FAILED")
    succeeded = tuple(tid for tid, task in snapshot.items() if task["status"] == "SUCCEEDED")
    blocked = tuple(tid for tid, task in snapshot.items() if task["status"] in {"BLOCKED", "CANCELLED"})
    eligible = bool(snapshot) and not unfinished
    reason = "all scheduled tasks are terminal; verification may begin" if eligible else (
        "no tasks were scheduled" if not snapshot else "tasks remain queued or active")
    return ExecutionBarrierReport(eligible, unfinished, failed, succeeded, blocked, reason)
