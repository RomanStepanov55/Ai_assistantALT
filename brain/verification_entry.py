"""Controlled lifecycle gate into VERIFYING, composed from scheduler barrier and state.

Only transitions when scheduled tasks are non-empty and all are terminal. This
does not mark criteria complete or assert that outputs are truthful.
"""
from dataclasses import dataclass
from .cognitive_state_manager import CognitiveStateManager
from .contracts import CycleStatus
from .execution_barrier import evaluate_execution_barrier, ExecutionBarrierReport
from .task_orchestrator import AgentScheduler


@dataclass(frozen=True)
class VerificationEntryReport:
    entered: bool
    barrier: ExecutionBarrierReport
    state_revision: int | None
    reason: str


def enter_verification(state: CognitiveStateManager, scheduler: AgentScheduler, *, expected_revision: int | None = None) -> VerificationEntryReport:
    if state.status != CycleStatus.EXECUTING:
        raise RuntimeError("verification entry requires cycle status EXECUTING")
    if expected_revision is not None and expected_revision != state.revision:
        raise RuntimeError("state revision conflict before verification entry")
    barrier=evaluate_execution_barrier(state,scheduler)
    if not barrier.eligible_for_verification:
        return VerificationEntryReport(False,barrier,None,barrier.reason)
    revision=state.transition(CycleStatus.VERIFYING,reason="scheduler execution barrier satisfied",expected_revision=state.revision)
    return VerificationEntryReport(True,barrier,revision,"entered VERIFYING; truth and criteria remain unverified")
