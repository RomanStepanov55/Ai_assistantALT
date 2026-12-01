"""Conservative checkpoint recovery and validated state-event replay.

Recovery reconstructs a candidate checkpoint only. It never mutates live state,
executes external work, or authorizes retry/resume.
"""
from __future__ import annotations
from copy import deepcopy
from .contracts import CycleCheckpoint, CycleStatus
from .cycle_controller import CycleController


class ReplayError(ValueError):
    pass


class RecoveryManager:
    """Replay a strict allowlist of state events from a verified checkpoint."""

    ALLOWED = {"state_patch", "steps_updated", "evidence_ids_updated",
               "budget_snapshot_updated", "lifecycle_transition"}
    # Envelope events describe mutation attempts, not state deltas. They are
    # inspected for open operations but never replayed as facts.
    ENVELOPE = {"operation_prepared", "operation_applied", "operation_committed",
                "operation_aborted", "result_commit_prepared",
                "result_commit_committed", "result_commit_aborted"}
    # Evidence markers describe durable evidence mutations. They are not state
    # deltas either: the checkpoint carries the evidence view.
    EVIDENCE_MARKERS = {"evidence_recorded", "evidence_updated"}

    def recover(self, store, cycle_id: str):
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ReplayError("cycle_id must be non-empty")
        try:
            store.verify()
            anchor = store.load_checkpoint(cycle_id)
        except Exception as exc:
            raise ReplayError(f"journal integrity or checkpoint loading failed: {type(exc).__name__}") from exc
        if anchor is None:
            raise ReplayError("checkpoint is required; refusing speculative recovery")
        if not isinstance(anchor, dict) or anchor.get("cycle_id") != cycle_id:
            raise ReplayError("checkpoint anchor identity mismatch")
        try:
            checkpoint = CycleCheckpoint.from_dict(anchor["payload"])
        except Exception as exc:
            raise ReplayError("checkpoint payload is invalid") from exc
        if checkpoint.cycle_id != cycle_id:
            raise ReplayError("checkpoint cycle_id mismatch")
        try:
            events = store.events(cycle_id=cycle_id, after_seq=anchor["seq"])
        except Exception as exc:
            raise ReplayError("journal event retrieval failed") from exc
        if not isinstance(events, list):
            raise ReplayError("journal events must be a list")
        payload = deepcopy(checkpoint.to_dict())
        controller = CycleController(checkpoint.status)
        last_seq = anchor["seq"]
        replayed_types = []
        open_operations = {}
        for event in events:
            if not isinstance(event, dict):
                raise ReplayError("event envelope must be dict")
            seq = event.get("seq")
            if isinstance(seq, bool) or not isinstance(seq, int) or seq <= last_seq:
                raise ReplayError("event sequence is malformed or not strictly increasing")
            last_seq = seq
            if event.get("cycle_id") != cycle_id:
                raise ReplayError("cross-cycle event encountered")
            kind, data = event.get("event_type"), event.get("payload")
            if not isinstance(data, dict):
                raise ReplayError("event payload must be a dict")
            if kind in self.EVIDENCE_MARKERS:
                if (not isinstance(data.get("evidence_id"), str)
                        or not data["evidence_id"].strip()):
                    raise ReplayError("evidence marker is malformed")
                replayed_types.append(kind)
                continue
            if kind in self.ENVELOPE:
                if kind.startswith("operation_"):
                    key = data.get("op_id")
                else:
                    key = data.get("task_id")
                if not isinstance(kind, str) or not isinstance(key, str) or not key.strip():
                    raise ReplayError("operation envelope is malformed")
                if kind in {"operation_prepared", "result_commit_prepared"}:
                    open_operations[key] = kind
                elif kind in {"operation_committed", "operation_aborted",
                              "result_commit_committed", "result_commit_aborted"}:
                    open_operations.pop(key, None)
                replayed_types.append(kind)
                continue
            if not isinstance(kind, str) or kind not in self.ALLOWED:
                raise ReplayError(f"unsafe or unknown replay event: {kind}")
            try:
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
                CycleCheckpoint.from_dict(payload)
            except ReplayError:
                raise
            except Exception as exc:
                raise ReplayError(f"event replay validation failed at seq {seq}: {type(exc).__name__}") from exc
            replayed_types.append(kind)
        recovered = CycleCheckpoint.from_dict(payload)
        needs_reconciliation = (recovered.status in {CycleStatus.EXECUTING, CycleStatus.RECOVERING}
                                or bool(open_operations))
        if open_operations:
            note = ("Unfinished operations are not replayed; inspect and reconcile before retry. "
                    + ", ".join(f"{op_id}:{kind}" for op_id, kind in sorted(open_operations.items())))
        elif needs_reconciliation:
            note = "External side effects are not replayed; inspect and reconcile before retry."
        else:
            note = ""
        return {"checkpoint": recovered, "replayed_events": len(events),
                "replayed_event_types": tuple(replayed_types),
                "anchor_seq": anchor["seq"], "last_replayed_seq": last_seq,
                "open_operations": tuple(sorted(open_operations)),
                "needs_reconciliation": needs_reconciliation,
                "reconciliation_note": note}
