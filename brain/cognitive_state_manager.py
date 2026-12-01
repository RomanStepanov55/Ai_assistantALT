"""Single-owner mutable cognitive cycle state for ACA foundation.

This module is standalone and intentionally not wired into the legacy runtime.
Callers receive defensive snapshots, not the manager's internal dictionaries.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .contracts import CycleCheckpoint, CycleStatus
from .cycle_controller import CycleController, Transition


class StateConflict(RuntimeError):
    """Raised when an optimistic revision check fails."""


@dataclass(frozen=True)
class StateSnapshot:
    checkpoint: CycleCheckpoint
    revision: int


class CognitiveStateManager:
    """Owns cycle status, checkpoint state, and revision increments."""

    def __init__(self, checkpoint: CycleCheckpoint):
        if not isinstance(checkpoint, CycleCheckpoint):
            raise TypeError("checkpoint must be a CycleCheckpoint")
        self._checkpoint = CycleCheckpoint.from_dict(checkpoint.to_dict())
        self._controller = CycleController(checkpoint.status)
        self._revision = 0

    @classmethod
    def create(cls, cycle_id: str, goal: str, *, updated_at: float = 0.0,
               budget: Optional[dict] = None) -> "CognitiveStateManager":
        checkpoint = CycleCheckpoint(cycle_id=cycle_id, status=CycleStatus.CREATED,
                                    goal=goal, updated_at=updated_at,
                                    budget=budget or {})
        return cls(checkpoint)

    @property
    def status(self) -> CycleStatus:
        return self._controller.status

    @property
    def revision(self) -> int:
        return self._revision

    @property
    def checkpoint(self) -> CycleCheckpoint:
        """Defensive checkpoint view kept for existing read-only callers."""
        payload = deepcopy(self._checkpoint.to_dict())
        payload["status"] = self._controller.status.value
        return CycleCheckpoint.from_dict(payload)

    @classmethod
    def from_checkpoint(cls, checkpoint: CycleCheckpoint, *,
                        revision: int = 0) -> "CognitiveStateManager":
        """Restore a manager at an explicit durable revision.

        The revision is runtime metadata, not the checkpoint schema version.
        """
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
            raise ValueError("revision must be a non-negative integer")
        manager = cls(checkpoint)
        manager._revision = revision
        return manager

    def snapshot(self) -> StateSnapshot:
        payload = deepcopy(self._checkpoint.to_dict())
        payload["status"] = self._controller.status.value
        return StateSnapshot(CycleCheckpoint.from_dict(payload), self._revision)

    def update_state(self, patch: dict, *, expected_revision: Optional[int] = None) -> int:
        if not isinstance(patch, dict):
            raise TypeError("patch must be a dict")
        self._check_revision(expected_revision)
        updated = deepcopy(self._checkpoint.state)
        updated.update(deepcopy(patch))
        self._checkpoint.state = updated
        self._revision += 1
        return self._revision

    def set_step_lists(self, *, completed=None, pending=None,
                       expected_revision: Optional[int] = None) -> int:
        self._check_revision(expected_revision)
        completed = self._checkpoint.completed_step_ids if completed is None else completed
        pending = self._checkpoint.pending_step_ids if pending is None else pending
        # Reconstruct through the contract validator to reject overlap/invalid values.
        payload = deepcopy(self._checkpoint.to_dict())
        payload["completed_step_ids"] = list(completed)
        payload["pending_step_ids"] = list(pending)
        candidate = CycleCheckpoint.from_dict(payload)
        self._checkpoint.completed_step_ids = candidate.completed_step_ids
        self._checkpoint.pending_step_ids = candidate.pending_step_ids
        self._revision += 1
        return self._revision

    def set_evidence_ids(self, evidence_ids, *, expected_revision: Optional[int] = None) -> int:
        self._check_revision(expected_revision)
        payload = deepcopy(self._checkpoint.to_dict())
        payload["evidence_ids"] = list(evidence_ids)
        candidate = CycleCheckpoint.from_dict(payload)
        self._checkpoint.evidence_ids = candidate.evidence_ids
        self._revision += 1
        return self._revision

    def transition(self, target: CycleStatus, *, reason: str = "",
                   success_criteria_met: bool = False,
                   verification_passed: bool = False,
                   expected_revision: Optional[int] = None) -> Transition:
        self._check_revision(expected_revision)
        result = self._controller.transition(target, reason=reason,
                    success_criteria_met=success_criteria_met,
                    verification_passed=verification_passed)
        self._checkpoint.status = result.current
        self._revision += 1
        return result

    def replace_budget_snapshot(self, snapshot: dict, *,
                               expected_revision: Optional[int] = None) -> int:
        self._check_revision(expected_revision)
        if not isinstance(snapshot, dict):
            raise TypeError("budget snapshot must be a dict")
        self._checkpoint.budget = deepcopy(snapshot)
        self._revision += 1
        return self._revision

    def _check_revision(self, expected: Optional[int]) -> None:
        if expected is not None and expected != self._revision:
            raise StateConflict(f"revision conflict: expected {expected}, current {self._revision}")
