"""Explicit lifecycle transition guard for the ACA 2.0 kernel foundation.

This module is deliberately standalone: it does not mutate legacy runtime state.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .contracts import CycleStatus


class InvalidTransition(ValueError):
    """Raised when a requested lifecycle transition is not permitted."""


@dataclass(frozen=True)
class Transition:
    previous: CycleStatus
    current: CycleStatus
    reason: str = ""


# Forward progress is intentionally explicit; transitions cannot skip stages.
_FORWARD = {
    CycleStatus.CREATED: {CycleStatus.UNDERSTANDING},
    CycleStatus.UNDERSTANDING: {CycleStatus.RETRIEVING, CycleStatus.REASONING},
    CycleStatus.RETRIEVING: {CycleStatus.REASONING},
    CycleStatus.REASONING: {CycleStatus.PLANNING},
    CycleStatus.PLANNING: {CycleStatus.DELEGATING, CycleStatus.EXECUTING},
    CycleStatus.DELEGATING: {CycleStatus.EXECUTING},
    CycleStatus.EXECUTING: {CycleStatus.VERIFYING},
    CycleStatus.VERIFYING: {CycleStatus.REFLECTING},
    CycleStatus.REFLECTING: {CycleStatus.COMPLETED},
}

_TERMINAL = {CycleStatus.COMPLETED, CycleStatus.CANCELLED}
_RECOVERY_TARGETS = set(_FORWARD) | {CycleStatus.VERIFYING, CycleStatus.REFLECTING}


class CycleController:
    """Pure transition validator; state ownership remains with its caller."""

    def __init__(self, initial: CycleStatus = CycleStatus.CREATED):
        if not isinstance(initial, CycleStatus):
            initial = CycleStatus(initial)
        self._status = initial

    @property
    def status(self) -> CycleStatus:
        return self._status

    def transition(
        self,
        target: CycleStatus,
        *,
        reason: str = "",
        success_criteria_met: bool = False,
        verification_passed: bool = False,
    ) -> Transition:
        if not isinstance(target, CycleStatus):
            target = CycleStatus(target)
        current = self._status

        if current == target:
            raise InvalidTransition("self-transition is not permitted")
        if current in _TERMINAL:
            raise InvalidTransition(f"terminal cycle state {current.value} cannot transition")
        if target == CycleStatus.COMPLETED:
            if current != CycleStatus.REFLECTING:
                raise InvalidTransition("COMPLETED is reachable only from REFLECTING")
            if not (success_criteria_met and verification_passed):
                raise InvalidTransition("completion requires verified success criteria")
        elif target in {CycleStatus.CANCELLED, CycleStatus.FAILED}:
            # Explicitly allowed emergency exits from nonterminal states.
            pass
        elif target in {CycleStatus.PAUSED, CycleStatus.WAITING}:
            if current not in _FORWARD and current != CycleStatus.RECOVERING:
                raise InvalidTransition(f"{target.value} is not permitted from {current.value}")
        elif target == CycleStatus.RECOVERING:
            if current not in {CycleStatus.PAUSED, CycleStatus.WAITING, CycleStatus.FAILED}:
                raise InvalidTransition(f"RECOVERING is not permitted from {current.value}")
        elif current == CycleStatus.RECOVERING:
            if target not in _RECOVERY_TARGETS:
                raise InvalidTransition(f"recovery target {target.value} is not allowed")
        else:
            allowed = _FORWARD.get(current, set())
            if target not in allowed:
                raise InvalidTransition(f"{target.value} is not permitted from {current.value}")

        self._status = target
        return Transition(previous=current, current=target, reason=reason.strip())


def validate_transition(
    current: CycleStatus,
    target: CycleStatus,
    *,
    success_criteria_met: bool = False,
    verification_passed: bool = False,
) -> Optional[str]:
    """Return an error string without changing state, or None if allowed."""
    controller = CycleController(current)
    try:
        controller.transition(
            target,
            success_criteria_met=success_criteria_met,
            verification_passed=verification_passed,
        )
    except (InvalidTransition, ValueError) as exc:
        return str(exc)
    return None
