"""State-aware dispatch facade: bounded routing reservations reflected in cycle state.

This layer requires the cycle to be in DELEGATING, and it records only a
reservation plan. It does not execute agent work or persist external effects.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .agent_protocol import AgentRegistry
from .cognitive_state_manager import CognitiveStateManager
from .coordinator_registry import CoordinatorRegistry
from .dispatch_planner import DispatchPlan, plan_dispatch
from .task_orchestrator import AgentScheduler, TaskSpec


@dataclass(frozen=True)
class CycleDispatchResult:
    plan: DispatchPlan
    state_revision: Optional[int]
    recorded: bool

    @property
    def reserved(self) -> bool:
        return self.plan.reserved and self.recorded


class DispatchCompensationError(RuntimeError):
    """A rejected dispatch could not be fully undone; reconciliation required."""


def dispatch_into_cycle(task: TaskSpec, *, state: CognitiveStateManager,
                       coordinators: CoordinatorRegistry, agents: AgentRegistry,
                       scheduler: AgentScheduler) -> CycleDispatchResult:
    """Reserve and record a task only while the cycle is explicitly DELEGATING."""
    from .contracts import CycleStatus
    if not isinstance(state, CognitiveStateManager):
        raise TypeError("state must be CognitiveStateManager")
    if state.status != CycleStatus.DELEGATING:
        raise RuntimeError("dispatch requires cycle status DELEGATING")
    snap = state.snapshot()
    plan = plan_dispatch(task, coordinators=coordinators, agents=agents,
                         scheduler=scheduler)
    if not plan.reserved:
        return CycleDispatchResult(plan, None, False)
    patch = {"dispatch_assignments": list(snap.checkpoint.state.get("dispatch_assignments", []))}
    patch["dispatch_assignments"].append({
        "task_id": plan.task_id,
        "coordinator_id": plan.route.coordinator_id,
        "agent_id": plan.agent_id,
        "assignment_id": plan.assignment.assignment_id,
        "status": plan.assignment.status.value,
    })
    try:
        revision = state.update_state(patch, expected_revision=snap.revision)
    except Exception as exc:
        # Compensation is only safe while the reservation still exists; refund
        # the reservation budget only after the cancel provably succeeded.
        try:
            scheduler.cancel(task.task_id)
        except Exception as cancel_exc:
            raise DispatchCompensationError(
                "state update failed and the scheduler reservation could not be cancelled") from cancel_exc
        budget = getattr(scheduler, "budget", None)
        if budget is not None:
            try:
                budget.refund(steps=1, calls=1)
            except Exception as refund_exc:
                raise DispatchCompensationError(
                    "reservation was cancelled but its budget refund failed") from refund_exc
        raise exc
    return CycleDispatchResult(plan, revision, True)
