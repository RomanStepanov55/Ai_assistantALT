"""Deterministic wave planning for a declared task DAG.

A *wave* is the set of tasks that may be reserved right now: their dependencies
have all succeeded, they have no reservation yet, and no earlier assignment is
still in flight. The in-flight barrier is what makes wave discovery reproducible
and conservative: a task is never dispatched while an earlier reservation could
still fail and block it.

This module is read-only. It never reserves, starts or finishes work; it only
tells a caller what the next wave is and why a wave is not available.
"""
from __future__ import annotations

from dataclasses import dataclass

from .cognitive_state_manager import CognitiveStateManager
from .contracts import CycleStatus
from .task_orchestrator import AgentScheduler, TaskStatus

# Wave 1 is reserved in DELEGATING; later waves are reserved in EXECUTING.
DISPATCH_PHASES = frozenset({CycleStatus.DELEGATING, CycleStatus.EXECUTING})
_ACTIVE = frozenset({TaskStatus.ASSIGNED.value, TaskStatus.RUNNING.value})
_TERMINAL = frozenset({TaskStatus.SUCCEEDED.value, TaskStatus.FAILED.value,
                       TaskStatus.BLOCKED.value, TaskStatus.CANCELLED.value})


@dataclass(frozen=True)
class WaveReport:
    """The next dispatchable wave and the state of everything else."""

    dispatchable: bool
    wave_index: int
    ready_task_ids: tuple
    active_task_ids: tuple
    blocked_task_ids: tuple
    failed_task_ids: tuple
    succeeded_task_ids: tuple
    queued_task_ids: tuple
    wave_labels: tuple
    reason: str


def plan_next_wave(state: CognitiveStateManager,
                   scheduler: AgentScheduler) -> WaveReport:
    """Return the next wave without mutating any owner."""
    if not isinstance(state, CognitiveStateManager):
        raise TypeError("state must be CognitiveStateManager")
    if not isinstance(scheduler, AgentScheduler):
        raise TypeError("scheduler must be AgentScheduler")
    snapshot = scheduler.snapshot()
    labels = {}
    for index, bucket in enumerate(scheduler.dependency_waves(), start=1):
        for task_id in bucket:
            labels[task_id] = index
    wave_labels = tuple(sorted(labels.items()))
    active = tuple(sorted(tid for tid, record in snapshot.items()
                          if record["status"] in _ACTIVE))
    blocked = tuple(sorted(tid for tid, record in snapshot.items()
                           if record["status"] == TaskStatus.BLOCKED.value))
    failed = tuple(sorted(tid for tid, record in snapshot.items()
                          if record["status"] in {TaskStatus.FAILED.value,
                                                  TaskStatus.CANCELLED.value}))
    succeeded = tuple(sorted(tid for tid, record in snapshot.items()
                             if record["status"] == TaskStatus.SUCCEEDED.value))
    queued = tuple(sorted(tid for tid, record in snapshot.items()
                          if record["status"] == TaskStatus.QUEUED.value))
    status = state.status

    if status not in DISPATCH_PHASES:
        return WaveReport(False, 0, (), active, blocked, failed, succeeded, queued,
                          wave_labels,
                          f"cycle status {status.value} cannot dispatch a wave")
    if not snapshot:
        return WaveReport(False, 0, (), (), (), (), (), (), (), "no tasks are declared")
    if active:
        return WaveReport(False, 0, (), active, blocked, failed, succeeded, queued,
                          wave_labels,
                          "the current wave is still in flight; wait for its results")
    ready = tuple(task.task_id for task in scheduler.dependency_ready())
    if ready:
        index = min(labels[task_id] for task_id in ready)
        return WaveReport(True, index, ready, (), blocked, failed, succeeded, queued,
                          wave_labels, "ready tasks may be reserved in this order")
    if blocked or (failed and queued):
        return WaveReport(False, 0, (), (), blocked, failed, succeeded, queued,
                          wave_labels,
                          "no ready tasks; failure propagation blocked the remainder")
    if all(record["status"] in _TERMINAL for record in snapshot.values()):
        return WaveReport(False, 0, (), (), blocked, failed, succeeded, queued,
                          wave_labels, "all tasks are terminal; no further wave exists")
    return WaveReport(False, 0, (), (), blocked, failed, succeeded, queued,
                      wave_labels, "queued tasks have unsatisfied dependencies")
