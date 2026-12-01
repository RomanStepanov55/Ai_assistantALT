"""Deterministic, bounded task scheduler foundation for ACA 2.0.

This module schedules declared tasks only. It does not execute agent code, spawn
processes, or perform external actions; an executor must be separately governed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, Optional

from .budget_manager import BudgetManager


class TaskStatus(str, Enum):
    QUEUED = "QUEUED"
    ASSIGNED = "ASSIGNED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    description: str
    dependencies: tuple = ()
    required_capabilities: tuple = ()
    priority: int = 0

    def __post_init__(self):
        if not isinstance(self.task_id, str) or not self.task_id.strip():
            raise ValueError("task_id must be non-empty")
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("description must be non-empty")
        for name in ("dependencies", "required_capabilities"):
            value = getattr(self, name)
            if not isinstance(value, (tuple, list)) or any(not isinstance(x, str) or not x.strip() for x in value):
                raise ValueError(f"{name} must contain non-empty strings")
            object.__setattr__(self, name, tuple(x.strip() for x in value))
        if self.task_id in self.dependencies:
            raise ValueError("task cannot depend on itself")
        if len(set(self.dependencies)) != len(self.dependencies):
            # A repeated dependency is ambiguous: it would be counted twice by
            # any wave-depth computation and hides a planning mistake.
            raise ValueError("dependencies must not repeat")
        if isinstance(self.priority, bool) or not isinstance(self.priority, int):
            raise ValueError("priority must be an integer")


@dataclass(frozen=True)
class Assignment:
    assignment_id: str
    task_id: str
    agent_id: str
    status: TaskStatus = TaskStatus.ASSIGNED


@dataclass
class _TaskRecord:
    spec: TaskSpec
    status: TaskStatus = TaskStatus.QUEUED
    assignment: Optional[Assignment] = None
    outcome: str = ""


class SchedulerError(RuntimeError):
    pass


class AgentScheduler:
    """Task DAG scheduler with slot limits, capability matching and budget checks."""

    def __init__(self, *, max_parallel: int = 1, budget: Optional[BudgetManager] = None):
        if isinstance(max_parallel, bool) or not isinstance(max_parallel, int) or not 1 <= max_parallel <= 5:
            raise ValueError("max_parallel must be an integer from 1 to 5")
        self.max_parallel = max_parallel
        self.budget = budget
        self._tasks = {}
        self._assignment_ids = set()
        self._counter = 0

    def add_tasks(self, tasks: Iterable[TaskSpec]) -> None:
        incoming = list(tasks)
        if any(not isinstance(t, TaskSpec) for t in incoming):
            raise TypeError("tasks must be TaskSpec instances")
        ids = [t.task_id for t in incoming]
        if len(ids) != len(set(ids)) or any(tid in self._tasks for tid in ids):
            raise SchedulerError("duplicate task IDs")
        proposed = dict(self._tasks)
        proposed.update({t.task_id: _TaskRecord(t) for t in incoming})
        for record in proposed.values():
            missing = set(record.spec.dependencies) - set(proposed)
            if missing:
                raise SchedulerError(f"unknown dependencies for {record.spec.task_id}: {sorted(missing)}")
        self._validate_acyclic(proposed)
        self._tasks = proposed

    @staticmethod
    def _validate_acyclic(records):
        visiting, visited = set(), set()
        def visit(task_id):
            if task_id in visiting:
                raise SchedulerError("dependency cycle detected")
            if task_id in visited:
                return
            visiting.add(task_id)
            for dep in records[task_id].spec.dependencies:
                visit(dep)
            visiting.remove(task_id)
            visited.add(task_id)
        for task_id in records:
            visit(task_id)

    def _refresh_blocked(self):
        # Failure propagates transitively: a dependent of a blocked task is
        # blocked too. A single pass depends on dict insertion order, so repeat
        # until stable; the task graph is finite and already known to be acyclic.
        changed = True
        while changed:
            changed = False
            for record in self._tasks.values():
                if record.status != TaskStatus.QUEUED:
                    continue
                deps = [self._tasks[d].status for d in record.spec.dependencies]
                if any(s in {TaskStatus.FAILED, TaskStatus.BLOCKED, TaskStatus.CANCELLED}
                       for s in deps):
                    record.status = TaskStatus.BLOCKED
                    changed = True

    def dependency_ready(self) -> tuple:
        """Queued tasks whose dependencies have all succeeded.

        No capability filter is applied: this is the structural readiness
        frontier of the DAG. Routing decides later whether an agent can serve a
        task. Ordering is deterministic: priority descending, then task ID.
        """
        self._refresh_blocked()
        ready = [r.spec for r in self._tasks.values()
                 if r.status == TaskStatus.QUEUED
                 and all(self._tasks[d].status == TaskStatus.SUCCEEDED
                         for d in r.spec.dependencies)]
        return tuple(sorted(ready, key=lambda t: (-t.priority, t.task_id)))

    def ready_tasks(self, *, capabilities: Iterable[str] = ()) -> tuple:
        caps = set(capabilities)
        return tuple(spec for spec in self.dependency_ready()
                     if set(spec.required_capabilities).issubset(caps))

    def dependency_waves(self) -> tuple:
        """Return deterministic dependency waves as tuples of task IDs.

        Wave 1 contains tasks without dependencies. A task's wave is one plus
        the highest wave among its dependencies. Task IDs are sorted inside a
        wave, so a caller can dispatch a wave reproducibly.
        """
        resolved = {}
        visiting = set()

        def wave_of(task_id):
            if task_id in resolved:
                return resolved[task_id]
            if task_id in visiting:
                raise SchedulerError("dependency cycle detected")
            visiting.add(task_id)
            deps = self._tasks[task_id].spec.dependencies
            value = 1 + max((wave_of(dep) for dep in deps), default=0)
            visiting.remove(task_id)
            resolved[task_id] = value
            return value

        buckets = {}
        for task_id in self._tasks:
            buckets.setdefault(wave_of(task_id), []).append(task_id)
        return tuple(tuple(sorted(buckets[index])) for index in sorted(buckets))

    def assign(self, task_id: str, agent_id: str, *, capabilities: Iterable[str] = ()) -> Assignment:
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("agent_id must be non-empty")
        self._refresh_blocked()
        if task_id not in self._tasks:
            raise KeyError(task_id)
        record = self._tasks[task_id]
        if record.status != TaskStatus.QUEUED:
            raise SchedulerError(f"task is not queued: {record.status.value}")
        if not all(self._tasks[d].status == TaskStatus.SUCCEEDED for d in record.spec.dependencies):
            raise SchedulerError("dependencies are not satisfied")
        if not set(record.spec.required_capabilities).issubset(set(capabilities)):
            raise SchedulerError("agent lacks required capabilities")
        if self.budget is not None:
            self.budget.check(steps=1, calls=1)
        active = sum(r.status in {TaskStatus.ASSIGNED, TaskStatus.RUNNING} for r in self._tasks.values())
        if active >= self.max_parallel:
            raise SchedulerError("parallel slot limit reached")
        if self.budget is not None:
            self.budget.consume(steps=1, calls=1)
        self._counter += 1
        assignment_id = f"assignment-{self._counter}"
        if assignment_id in self._assignment_ids:
            raise SchedulerError("assignment ID collision")
        assignment = Assignment(assignment_id, task_id, agent_id.strip())
        self._assignment_ids.add(assignment_id)
        record.assignment = assignment
        record.status = TaskStatus.ASSIGNED
        return assignment

    def start(self, assignment_id: str) -> Assignment:
        record = self._by_assignment(assignment_id)
        if record.status != TaskStatus.ASSIGNED:
            raise SchedulerError("only assigned tasks can start")
        record.status = TaskStatus.RUNNING
        record.assignment = Assignment(record.assignment.assignment_id, record.spec.task_id,
                                       record.assignment.agent_id, TaskStatus.RUNNING)
        return record.assignment

    def finish(self, assignment_id: str, *, success: bool, outcome: str = "") -> TaskStatus:
        if not isinstance(success, bool):
            raise ValueError("success must be bool")
        record = self._by_assignment(assignment_id)
        if record.status not in {TaskStatus.ASSIGNED, TaskStatus.RUNNING}:
            raise SchedulerError("assignment is not active")
        record.status = TaskStatus.SUCCEEDED if success else TaskStatus.FAILED
        record.outcome = outcome.strip() if isinstance(outcome, str) else ""
        self._refresh_blocked()
        return record.status

    def remove_tasks(self, task_ids: Iterable[str]) -> None:
        """Remove only untouched queued tasks (registration compensation)."""
        ids = list(task_ids)
        if any(not isinstance(tid, str) or not tid.strip() for tid in ids):
            raise ValueError("task IDs must be non-empty strings")
        for tid in ids:
            record = self._tasks.get(tid)
            if record is None:
                raise KeyError(tid)
            if record.status != TaskStatus.QUEUED or record.assignment is not None:
                raise SchedulerError(f"task cannot be removed in state {record.status.value}")
        for tid in ids:
            self._tasks.pop(tid, None)

    def cancel(self, task_id: str) -> None:
        if task_id not in self._tasks:
            raise KeyError(task_id)
        record = self._tasks[task_id]
        if record.status not in {TaskStatus.QUEUED, TaskStatus.ASSIGNED}:
            raise SchedulerError("task cannot be cancelled in its current state")
        record.status = TaskStatus.CANCELLED
        self._refresh_blocked()

    def release(self, task_id: str) -> None:
        """Return an untouched reservation to QUEUED (dispatch compensation).

        Valid only for an ASSIGNED task that never started. This is not a
        cancellation: dependents must not be blocked by a reservation that
        cycle state never accepted, because the dispatch may be retried.
        """
        if task_id not in self._tasks:
            raise KeyError(task_id)
        record = self._tasks[task_id]
        if record.status != TaskStatus.ASSIGNED or record.assignment is None:
            raise SchedulerError("only an assigned, unstarted task can be released")
        assignment_id = record.assignment.assignment_id
        record.assignment = None
        record.status = TaskStatus.QUEUED
        record.outcome = ""
        # The counter is monotonic, so a released number is never reissued;
        # removing it from the identity set keeps snapshot comparison honest.
        self._assignment_ids.discard(assignment_id)

    def _by_assignment(self, assignment_id):
        for record in self._tasks.values():
            if record.assignment and record.assignment.assignment_id == assignment_id:
                return record
        raise SchedulerError(f"unknown assignment: {assignment_id}")

    def status(self, task_id: str) -> TaskStatus:
        self._refresh_blocked()
        return self._tasks[task_id].status

    def snapshot(self) -> dict:
        return {tid: {"status": r.status.value, "assignment_id": r.assignment.assignment_id if r.assignment else None,
                      "agent_id": r.assignment.agent_id if r.assignment else None, "outcome": r.outcome}
                for tid, r in sorted(self._tasks.items())}

    def restore_from_snapshot(self, records: dict) -> None:
        """Reconstruct scheduler bookkeeping from a declared cycle snapshot.

        This never starts new work: it replays recorded statuses only. The
        snapshot must cover every declared task; unknown or missing tasks,
        duplicate assignment IDs, slot-limit divergence, unmet dependencies and
        inconsistent blocked/queued states are refused. Validation is atomic:
        a refused snapshot leaves the scheduler unchanged.
        """
        if not isinstance(records, dict):
            raise TypeError("records must be a dict")
        unknown = set(records) - set(self._tasks)
        if unknown:
            raise SchedulerError(f"snapshot references unknown tasks: {sorted(unknown)}")
        missing = set(self._tasks) - set(records)
        if missing:
            raise SchedulerError(f"snapshot omits declared tasks: {sorted(missing)}")
        assignment_ids = set()
        proposed = {}
        for task_id, data in records.items():
            if not isinstance(data, dict):
                raise TypeError("record entries must be dicts")
            try:
                status = TaskStatus(data.get("status"))
            except Exception as exc:
                raise SchedulerError(f"invalid status for {task_id}") from exc
            outcome = data.get("outcome", "")
            if not isinstance(outcome, str):
                raise SchedulerError(f"invalid outcome for {task_id}")
            record = _TaskRecord(self._tasks[task_id].spec, status=status,
                                 outcome=outcome.strip())
            if status in {TaskStatus.ASSIGNED, TaskStatus.RUNNING,
                          TaskStatus.SUCCEEDED, TaskStatus.FAILED}:
                assignment_id = data.get("assignment_id")
                agent_id = data.get("agent_id")
                if not isinstance(assignment_id, str) or not assignment_id.strip():
                    raise SchedulerError(f"missing assignment ID for {task_id}")
                if not isinstance(agent_id, str) or not agent_id.strip():
                    raise SchedulerError(f"missing agent ID for {task_id}")
                if assignment_id in assignment_ids:
                    raise SchedulerError(f"duplicate assignment ID in snapshot: {assignment_id}")
                assignment_ids.add(assignment_id)
                record.assignment = Assignment(assignment_id, task_id, agent_id.strip(), status)
            elif status == TaskStatus.CANCELLED:
                # A cancelled reservation may still have an identity. Preserve
                # it so both owners report the same assignment.
                assignment_id = data.get("assignment_id")
                agent_id = data.get("agent_id")
                if assignment_id is not None or agent_id is not None:
                    if not isinstance(assignment_id, str) or not assignment_id.strip():
                        raise SchedulerError(f"invalid assignment ID for {task_id}")
                    if not isinstance(agent_id, str) or not agent_id.strip():
                        raise SchedulerError(f"invalid agent ID for {task_id}")
                    if assignment_id in assignment_ids:
                        raise SchedulerError(f"duplicate assignment ID in snapshot: {assignment_id}")
                    assignment_ids.add(assignment_id)
                    record.assignment = Assignment(assignment_id, task_id, agent_id.strip(), status)
            else:
                record.assignment = None
            proposed[task_id] = record

        failed_states = {TaskStatus.FAILED, TaskStatus.BLOCKED, TaskStatus.CANCELLED}
        # Cycle state records only dispatched tasks, so dependents that a local
        # failure cascade blocked have no dispatch record at all. Blocking is a
        # pure function of dependency status, so derive it during reconstruction
        # instead of demanding a record the state schema never stores. The graph
        # is acyclic, so a fixpoint is reached in at most len(proposed) passes.
        changed = True
        while changed:
            changed = False
            for record in proposed.values():
                if record.status != TaskStatus.QUEUED:
                    continue
                if any(proposed[d].status in failed_states for d in record.spec.dependencies):
                    record.status = TaskStatus.BLOCKED
                    changed = True
        for task_id, record in proposed.items():
            dep_statuses = [proposed[d].status for d in record.spec.dependencies]
            if record.status in {TaskStatus.ASSIGNED, TaskStatus.RUNNING,
                                 TaskStatus.SUCCEEDED, TaskStatus.FAILED}:
                unmet = [dependency for dependency in record.spec.dependencies
                         if proposed[dependency].status != TaskStatus.SUCCEEDED]
                if unmet:
                    raise SchedulerError(
                        f"{task_id} is {record.status.value} with unsatisfied "
                        f"dependencies: {sorted(unmet)}")
            elif record.status == TaskStatus.BLOCKED:
                if not record.spec.dependencies:
                    raise SchedulerError(f"{task_id} is BLOCKED without dependencies")
                if not any(state in failed_states for state in dep_statuses):
                    raise SchedulerError(
                        f"{task_id} is BLOCKED without a failed dependency")
            elif record.status == TaskStatus.QUEUED:
                if any(state in failed_states for state in dep_statuses):
                    # Unreachable after derivation; kept as a guard against a
                    # future change that stops deriving blocked dependents.
                    raise SchedulerError(
                        f"{task_id} is QUEUED with a failed dependency; expected BLOCKED")
        active = sum(r.status in {TaskStatus.ASSIGNED, TaskStatus.RUNNING}
                     for r in proposed.values())
        if active > self.max_parallel:
            raise SchedulerError("snapshot exceeds max_parallel")
        self._tasks = proposed
        self._assignment_ids = assignment_ids
        counter = 0
        for assignment_id in assignment_ids:
            suffix = assignment_id.rsplit("-", 1)[-1]
            if suffix.isdigit():
                counter = max(counter, int(suffix))
        self._counter = counter
