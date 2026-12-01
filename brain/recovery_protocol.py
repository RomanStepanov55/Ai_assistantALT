"""Explicit recovery protocol labels for ACA 2.0.

The protocol itself lives in :meth:`brain.cycle_runtime.CycleRuntime.recover`,
because recovery needs the owners and the store. This module only fixes the
vocabulary: the ordered steps, their verdicts, and the single classification a
caller can branch on. Keeping it separate makes the protocol inspectable in
tests and documentation instead of being implied by a chain of ``if`` blocks.

The protocol never executes, retries or replays external work. A step verdict
describes *bookkeeping*, not external truth.
"""
from __future__ import annotations

from dataclasses import dataclass

# Step verdicts.
OK = "OK"
FINALIZED = "FINALIZED"
INCOMPLETE = "INCOMPLETE"
REFUSED = "REFUSED"
SKIPPED = "SKIPPED"

# Caller-facing classification.
CLEAN = "CLEAN"
BOOKKEEPING_FINALIZED = "BOOKKEEPING_FINALIZED"
MANUAL_REVIEW = "MANUAL_REVIEW"
RECOVERY_REFUSED = "RECOVERY_REFUSED"

# Ordered protocol. Each name is emitted exactly once by a completed call.
STEPS = (
    "inspect_durable_state",
    "verify_integrity",
    "validate_checkpoint",
    "classify_operations",
    "validate_evidence",
    "validate_budget",
    "reconstruct_owners",
    "verify_invariants",
    "decide",
)

_ORDER = {name: index for index, name in enumerate(STEPS)}


@dataclass(frozen=True)
class RecoveryStep:
    name: str
    verdict: str
    detail: str = ""

    def __post_init__(self):
        if self.name not in _ORDER:
            raise ValueError(f"unknown recovery step: {self.name}")
        if self.verdict not in {OK, FINALIZED, INCOMPLETE, REFUSED, SKIPPED}:
            raise ValueError(f"unknown recovery verdict: {self.verdict}")


def classification(steps) -> str:
    """Collapse step verdicts into one conservative classification."""
    steps = tuple(steps)
    if not steps:
        return RECOVERY_REFUSED
    verdicts = {step.verdict for step in steps}
    if REFUSED in verdicts:
        return RECOVERY_REFUSED
    if INCOMPLETE in verdicts:
        return MANUAL_REVIEW
    if FINALIZED in verdicts:
        return BOOKKEEPING_FINALIZED
    if verdicts == {SKIPPED}:
        return MANUAL_REVIEW
    return CLEAN


def ordered(steps) -> tuple:
    """Return steps in protocol order so reports are deterministic."""
    return tuple(sorted(steps, key=lambda step: _ORDER[step.name]))
