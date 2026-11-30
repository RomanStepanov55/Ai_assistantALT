"""Explicit bridge between cycle snapshots and the local event journal.

Callers must invoke this bridge at mutation boundaries. It does not intercept
state/scheduler changes or claim transactional consistency across SQLite and memory.
"""
from .contracts import CycleCheckpoint, CycleStatus
from .cognitive_state_manager import CognitiveStateManager
from .local_event_store import LocalEventStore


class CycleJournalBridge:
    def __init__(self, store: LocalEventStore):
        if not isinstance(store, LocalEventStore):
            raise TypeError("store must be LocalEventStore")
        self.store=store

    def checkpoint(self, state: CognitiveStateManager):
        if not isinstance(state,CognitiveStateManager):
            raise TypeError("state must be CognitiveStateManager")
        payload=state.snapshot().checkpoint.to_dict()
        return self.store.save_checkpoint(payload["cycle_id"],payload)

    def state_patch(self, state: CognitiveStateManager, patch: dict):
        if not isinstance(state,CognitiveStateManager):
            raise TypeError("state must be CognitiveStateManager")
        if not isinstance(patch,dict):
            raise TypeError("patch must be dict")
        cycle_id=state.snapshot().checkpoint.cycle_id
        return self.store.append(cycle_id,"state_patch",{"patch":patch})

    def steps_updated(self, state: CognitiveStateManager, *, completed=None,pending=None):
        snap=state.snapshot().checkpoint
        payload={"completed":snap.completed_step_ids if completed is None else completed,
                 "pending":snap.pending_step_ids if pending is None else pending}
        return self.store.append(snap.cycle_id,"steps_updated",payload)

    def evidence_ids_updated(self, state: CognitiveStateManager, evidence_ids):
        snap=state.snapshot().checkpoint
        return self.store.append(snap.cycle_id,"evidence_ids_updated",{"evidence_ids":evidence_ids})

    def budget_updated(self, state: CognitiveStateManager, snapshot: dict):
        snap=state.snapshot().checkpoint
        return self.store.append(snap.cycle_id,"budget_snapshot_updated",{"snapshot":snapshot})

    def transition(self, state: CognitiveStateManager, target: CycleStatus, *,
                   reason: str="", success_criteria_met: bool=False,
                   verification_passed: bool=False):
        snap=state.snapshot().checkpoint
        return self.store.append(snap.cycle_id,"lifecycle_transition",{
            "target":target.value if isinstance(target,CycleStatus) else CycleStatus(target).value,
            "reason":reason,"success_criteria_met":success_criteria_met,
            "verification_passed":verification_passed})
