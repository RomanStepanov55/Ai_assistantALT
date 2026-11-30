"""Bounded composition seam for coordinator routing and agent scheduling.

This composes existing registries but still only creates scheduler reservations.
It does not execute tasks or agent code.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .agent_protocol import AgentRegistry
from .coordinator_registry import CoordinatorRegistry, RouteDecision
from .task_orchestrator import AgentScheduler, Assignment, TaskSpec


@dataclass(frozen=True)
class DispatchPlan:
    task_id: str
    route: RouteDecision
    agent_id: Optional[str]
    assignment: Optional[Assignment]
    reason: str

    @property
    def reserved(self) -> bool:
        return self.assignment is not None


def plan_dispatch(task: TaskSpec, *, coordinators: CoordinatorRegistry,
                  agents: AgentRegistry, scheduler: AgentScheduler) -> DispatchPlan:
    """Route and reserve one compatible agent; failures are explicit and side-effect-free."""
    if not isinstance(task, TaskSpec):
        raise TypeError("task must be TaskSpec")
    if not isinstance(coordinators, CoordinatorRegistry):
        raise TypeError("coordinators must be CoordinatorRegistry")
    if not isinstance(agents, AgentRegistry):
        raise TypeError("agents must be AgentRegistry")
    if not isinstance(scheduler, AgentScheduler):
        raise TypeError("scheduler must be AgentScheduler")
    route = coordinators.route(task)
    if route.coordinator_id is None:
        return DispatchPlan(task.task_id, route, None, None, route.reason)
    candidates = [a for a in agents.enabled()
                  if set(task.required_capabilities).issubset(set(a.capabilities))]
    candidates.sort(key=lambda a:a.agent_id)
    if not candidates:
        return DispatchPlan(task.task_id, route, None, None,
                           "routed coordinator exists, but no enabled agent covers task capabilities")
    # The scheduler remains authoritative for DAG, slots and budget checks.
    try:
        assignment = scheduler.assign(task.task_id, candidates[0].agent_id,
                                     capabilities=candidates[0].capabilities)
    except Exception as exc:
        # Keep scheduler rejection explicit; never hide it as successful routing.
        return DispatchPlan(task.task_id, route, candidates[0].agent_id, None,
                           f"scheduler rejected reservation: {type(exc).__name__}: {exc}")
    return DispatchPlan(task.task_id, route, candidates[0].agent_id, assignment,
                       "routed and reserved; execution not started")
