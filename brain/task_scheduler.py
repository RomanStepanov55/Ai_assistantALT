"""Deterministic, bounded task scheduler foundation for ACA 2.0.

This component reserves work; it does not execute agents or external actions.
"""
from __future__ import annotations
from dataclasses import dataclass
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
        for field_name in ("dependencies", "required_capabilities"):
            value = getattr(self, field_name)
            if not isinstance(value, (tuple, list)) or any(not isinstance(x, str) or not x.strip() for x in value):
                raise ValueError(f"{field_name} must be a sequence of non-empty strings")
            if len(set(value)) != len(value):
                raise ValueError(f"{field_name} must not contain duplicates")
        if isinstance(self.priority, bool) or not isinstance(self.priority, int):
            raise ValueError("priority must be an integer")
        object.__setattr__(self, "dependencies", tuple(x.strip() for x in self.dependencies))
        object.__setattr__(self, "required_capabilities", tuple(x.strip() for x in self.required_capabilities))
        object.__setattr__(self, "task_id", self.task_id.strip())
        object.__setattr__(self, "description", self.description.strip())


@dataclass(frozen=True)
class Assignment:
    task_id: str
    agent_id: str
    assignment_id: str
    slot: int


class TaskScheduler:
    """Select ready DAG tasks and reserve bounded slots without running them."""

    def __init__(self, tasks: Iterable[TaskSpec], *, max_slots: int = 1,
                 budget: Optional[BudgetManager] = None):
        if isinstance(max_slots, bool) or not isinstance(max_slots, int) or not 1 <= max_slots <= 5:
            raise ValueError("max_slots must be an integer from 1 to 5")
        tasks = list(tasks)
        if any(not isinstance(t, TaskSpec) for t in tasks):
            raise TypeError("tasks must be TaskSpec instances")
        self.tasks = {}
        for task in tasks:
            if task.task_id in self.tasks:
                raise ValueError(f"duplicate task_id: {task.task_id}")
            self.tasks[task.task_id] = task
        for task in tasks:
            unknown = set(task.dependencies) - set(self.tasks)
            if unknown:
                raise ValueError(f"unknown dependencies for {task.task_id}: {sorted(unknown)}")
            if task.task_id in task.dependencies:
                raise ValueError(f"task cannot depend on itself: {task.task_id}")
        self._detect_cycles()
        self.max_slots = max_slots
        self.budget = budget
        self.status = {task.task_id: TaskStatus.QUEUED for task in tasks}
        self.assignments = {}
        self._active = {}
        self._finished = {}
        self._assignment_counter = 0

    def _detect_cycles(self):
        visiting, visited = set(), set()
        def visit(node):
            if node in visiting:
                raise ValueError("dependency cycle detected")
            if node in visited:
                return
            visiting.add(node)
            for dep in self.tasks[node].dependencies:
                visit(dep)
            visiting.remove(node)
            visited.add(node)
        for node in self.tasks:
            visit(node)

    @property
    def active_slots(self):
        return len(self._active)

    def ready_tasks(self):
        ready = [t for t in self.tasks.values() if self.status[t.task_id] == TaskStatus.QUEUED
                 and all(self.status[d] == TaskStatus.SUCCEEDED for d in t.dependencies)]
        return sorted(ready, key=lambda t: (-t.priority, t.task_id))

    def _refresh_blocked(self):
        changed = True
        while changed:
            changed = False
            for tid, task in self.tasks.items():
                if self.status[tid] == TaskStatus.QUEUED and any(
                    self.status[d] in {TaskStatus.FAILED, TaskStatus.BLOCKED, TaskStatus.CANCELLED}
                    for d in task.dependencies
                ):
                    self.status[tid] = TaskStatus.BLOCKED
                    changed = True

    def assign(self, agent_id: str, capabilities: Iterable[str], *, task_id: Optional[str] = None):
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("agent_id must be non-empty")
        if not isinstance(capabilities, (list, tuple, set, frozenset)):
            raise ValueError("capabilities must be a sequence")
        capabilities = set(capabilities)
        if any(not isinstance(c, str) or not c.strip() for c in capabilities):
            raise ValueError("capabilities must be non-empty strings")
        ready = self.ready_tasks()
        candidates = ready
        if task_id is not None:
            candidates = [t for t in candidates if t.task_id == task_id]
        agent_caps = {c.strip() for c in capabilities}
        candidates = [t for t in candidates if set(t.required_capabilities) <= agent_caps]
        if not candidates:
            return None
        # Do not route around the highest-priority ready task merely because this
        # caller lacks its capabilities; that would silently invert priority.
        if task_id is None and candidates[0].task_id != ready[0].task_id:
            return None
        task = candidates[0]
        if self.budget is not None:
            self.budget.check(steps=1, calls=1)
        if self.active_slots >= self.max_slots:
            return None
        if self.budget is not None:
            self.budget.consume(steps=1, calls=1)
        self._assignment_counter += 1
        assignment = Assignment(task.task_id, agent_id.strip(),
                               f"assignment-{self._assignment_counter}", self.active_slots)
        self.status[task.task_id] = TaskStatus.ASSIGNED
        self.assignments[task.task_id] = assignment
        self._active[task.task_id] = assignment
        return assignment

    def start(self, task_id: str):
        if self.status.get(task_id) != TaskStatus.ASSIGNED:
            raise ValueError("task must be assigned before start")
        self.status[task_id] = TaskStatus.RUNNING

    def finish(self, task_id: str, *, success: bool, result_id: str = ""):
        if self.status.get(task_id) != TaskStatus.RUNNING:
            raise ValueError("task must be running before finish")
        if not isinstance(success, bool):
            raise ValueError("success must be Boolean")
        self.status[task_id] = TaskStatus.SUCCEEDED if success else TaskStatus.FAILED
        self._active.pop(task_id, None)
        self._finished[task_id] = result_id.strip() if isinstance(result_id, str) else ""
        self._refresh_blocked()

    def cancel(self, task_id: str):
        if task_id not in self.tasks:
            raise KeyError(task_id)
        if self.status[task_id] in {TaskStatus.SUCCEEDED, TaskStatus.FAILED, TaskStatus.BLOCKED, TaskStatus.CANCELLED}:
            return False
        self.status[task_id] = TaskStatus.CANCELLED
        self._active.pop(task_id, None)
        self._refresh_blocked()
        return True

    def snapshot(self):
        return {"max_slots": self.max_slots, "status": {k:v.value for k,v in self.status.items()},
                "assignments": {k: {"agent_id":v.agent_id,"assignment_id":v.assignment_id,"slot":v.slot}
                                for k,v in self.assignments.items()},
                "active_slots": sorted(self._active), "finished": dict(self._finished)}
