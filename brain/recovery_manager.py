"""Conservative checkpoint recovery and pure event replay foundation.

Replay never re-runs external work. Unknown event types fail closed.
"""
from __future__ import annotations
from copy import deepcopy
from .contracts import CycleCheckpoint, CycleStatus
from .cycle_controller import CycleController


class ReplayError(ValueError):
    pass


class RecoveryManager:
    """Build a recovered checkpoint by applying only declared state events."""

    ALLOWED = {"state_patch", "steps_updated", "evidence_ids_updated",
               "budget_snapshot_updated", "lifecycle_transition"}

    def recover(self, store, cycle_id: str):
        store.verify()
        anchor = store.load_checkpoint(cycle_id)
        if anchor is None:
            raise ReplayError("checkpoint is required; refusing speculative recovery")
        checkpoint = CycleCheckpoint.from_dict(anchor["payload"])
        if checkpoint.cycle_id != cycle_id:
            raise ReplayError("checkpoint cycle_id mismatch")
        events = store.events(cycle_id=cycle_id, after_seq=anchor["seq"])
        payload = deepcopy(checkpoint.to_dict())
        controller = CycleController(checkpoint.status)
        for event in events:
            if event["cycle_id"] != cycle_id:
                raise ReplayError("cross-cycle event encountered")
            kind, data = event["event_type"], event["payload"]
            if kind not in self.ALLOWED:
                raise ReplayError(f"unsafe or unknown replay event: {kind}")
            if not isinstance(data, dict):
                raise ReplayError("event payload must be a dict")
            if kind == "state_patch":
                patch = data.get("patch")
                if not isinstance(patch, dict):
                    raise ReplayError("state_patch requires dict patch")
                state = deepcopy(payload["state"])
                state.update(deepcopy(patch))
                payload["state"] = state
            elif kind == "steps_updated":
                candidate = deepcopy(payload)
                candidate["completed_step_ids"] = data.get("completed", payload["completed_step_ids"])
                candidate["pending_step_ids"] = data.get("pending", payload["pending_step_ids"])
                payload = CycleCheckpoint.from_dict(candidate).to_dict()
            elif kind == "evidence_ids_updated":
                payload["evidence_ids"] = data.get("evidence_ids")
                payload = CycleCheckpoint.from_dict(payload).to_dict()
            elif kind == "budget_snapshot_updated":
                snapshot = data.get("snapshot")
                if not isinstance(snapshot, dict):
                    raise ReplayError("budget snapshot must be dict")
                payload["budget"] = deepcopy(snapshot)
            elif kind == "lifecycle_transition":
                target = CycleStatus(data.get("target"))
                result = controller.transition(target,
                    success_criteria_met=data.get("success_criteria_met", False),
                    verification_passed=data.get("verification_passed", False),
                    reason=data.get("reason", "replayed"))
                payload["status"] = result.current.value
            payload["status"] = controller.status.value
        recovered = CycleCheckpoint.from_dict(payload)
        # Interrupted EXECUTING is not automatically re-run; caller must reconcile.
        needs_reconciliation = recovered.status in {CycleStatus.EXECUTING, CycleStatus.RECOVERING}
        return {"checkpoint": recovered, "replayed_events": len(events),
                "needs_reconciliation": needs_reconciliation,
                "reconciliation_note": ("External side effects are not replayed; inspect and reconcile before retry."
                    if needs_reconciliation else "")}
