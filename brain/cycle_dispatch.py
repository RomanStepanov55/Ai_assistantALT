"""State-aware dispatch facade: bounded routing reservations reflected in cycle state.

Dispatch is allowed while the cycle is DELEGATING (first wave) or EXECUTING
(later waves in the same cycle). A later-wave reservation is only possible for a
task whose dependencies have already succeeded, because the scheduler enforces
the DAG before issuing a reservation. This layer records only a reservation plan;
it does not execute agent work or persist external effects.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .agent_protocol import AgentRegistry
from .cognitive_state_manager import CognitiveStateManager
from .contracts import CycleStatus
from .coordinator_registry import CoordinatorRegistry
from .dispatch_planner import DispatchPlan, plan_dispatch
from .task_orchestrator import AgentScheduler, TaskSpec

# Wave 1 is reserved while the cycle is still DELEGATING; every later wave is
# reserved while the cycle is EXECUTING. No other phase may add reservations.
DISPATCH_PHASES = frozenset({CycleStatus.DELEGATING, CycleStatus.EXECUTING})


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
    """Reserve and record a task while the cycle is DELEGATING or EXECUTING."""
    if not isinstance(state, CognitiveStateManager):
        raise TypeError("state must be CognitiveStateManager")
    if state.status not in DISPATCH_PHASES:
        raise RuntimeError(
            f"dispatch requires cycle status DELEGATING or EXECUTING, not {state.status.value}")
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
        # Compensation is only safe while the reservation still exists. The
        # reservation never started and cycle state never accepted it, so it is
        # released (not cancelled): dependents must stay runnable and a retry
        # must be able to reserve the same task again.
        try:
            scheduler.release(task.task_id)
        except Exception as release_exc:
            raise DispatchCompensationError(
                "state update failed and the scheduler reservation could not be released") from release_exc
        budget = getattr(scheduler, "budget", None)
        if budget is not None:
            try:
                budget.refund(steps=1, calls=1)
            except Exception as refund_exc:
                raise DispatchCompensationError(
                    "reservation was released but its budget refund failed") from refund_exc
        raise exc
    return CycleDispatchResult(plan, revision, True)
