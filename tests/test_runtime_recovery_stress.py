"""Recovery stress matrix over damaged journals and checkpoints.

Recovery here is local bookkeeping only: it never re-executes work, never
retries an operation and never overwrites the live owners.
"""
import pytest

from brain.contracts import CycleStatus
from brain.local_event_store import _canonical
from brain.runtime_invariants import check_invariants

from runtime_harness import (build_runtime, evidence_record, reserve, start,
                             success_result, to_delegating)


def executing(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    dispatched = reserve(ctx.runtime)
    start(ctx.runtime, dispatched.payload["assignment_id"])
    evidence_record(ctx.evidence)
    ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    return ctx


def rewrite_checkpoint(ctx, mutate):
    loaded = ctx.store.load_runtime_checkpoint(ctx.cycle_id)
    payload = loaded["payload"]
    mutate(payload)
    checksum = ctx.store._checkpoint_checksum(payload, loaded["journal_seq"])
    ctx.store._db.execute(
        "UPDATE runtime_checkpoints SET payload=?, checksum=? WHERE cycle_id=?",
        (_canonical(payload), checksum, ctx.cycle_id))
    ctx.store._db.commit()


def test_empty_database_refuses_recovery(tmp_path):
    ctx = build_runtime(tmp_path)
    report = ctx.runtime.recover()
    assert report.restored is False
    assert "runtime checkpoint is missing" in report.reasons[0]


def test_tampered_checkpoint_checksum_is_rejected(tmp_path):
    ctx = executing(tmp_path)
    ctx.store._db.execute(
        "UPDATE runtime_checkpoints SET payload='{}' WHERE cycle_id=?", (ctx.cycle_id,))
    ctx.store._db.commit()
    report = ctx.runtime.recover()
    assert report.restored is False
    assert "journal integrity check failed" in report.reasons[0]


def test_invalid_revision_refuses_recovery(tmp_path):
    ctx = executing(tmp_path)
    rewrite_checkpoint(ctx, lambda payload: payload.__setitem__("revision", "one"))
    report = ctx.runtime.recover()
    assert report.restored is False
    assert "runtime checkpoint is invalid" in report.reasons[0]


def test_duplicate_receipt_in_checkpoint_is_reported(tmp_path):
    ctx = executing(tmp_path)

    def duplicate(payload):
        receipts = payload["checkpoint"]["state"]["agent_results"]
        payload["checkpoint"]["state"]["agent_results"] = receipts + receipts

    rewrite_checkpoint(ctx, duplicate)
    report = ctx.runtime.recover()
    assert report.restored is True
    assert report.needs_reconciliation is True
    assert any("duplicate agent result receipt" in reason for reason in report.reasons)


def test_malformed_task_specs_are_reported(tmp_path):
    ctx = executing(tmp_path)
    rewrite_checkpoint(ctx, lambda payload: payload["checkpoint"]["state"].__setitem__(
        "task_specs", "not-a-list"))
    report = ctx.runtime.recover()
    assert report.restored is True
    assert "task_specs is not a list" in report.reasons


def test_checkpoint_referencing_missing_evidence_is_reported(tmp_path):
    ctx = executing(tmp_path)

    def drop_evidence(payload):
        payload["checkpoint"]["evidence_ids"] = ["ghost"]
        payload["extras"]["evidence"] = {}

    rewrite_checkpoint(ctx, drop_evidence)
    report = ctx.runtime.recover()
    assert report.restored is True
    assert any("missing evidence" in reason for reason in report.reasons)


def test_dispatch_status_without_a_start_record_is_reported(tmp_path):
    ctx = executing(tmp_path)
    rewrite_checkpoint(ctx, lambda payload: payload["checkpoint"]["state"].__setitem__(
        "execution_started_assignment_ids", []))
    report = ctx.runtime.recover()
    assert report.restored is True
    assert any("without a recorded start" in reason for reason in report.reasons)


def test_receipt_for_a_non_terminal_task_is_reported(tmp_path):
    ctx = executing(tmp_path)

    def reopen(payload):
        for record in payload["checkpoint"]["state"]["dispatch_assignments"]:
            record["status"] = "RUNNING"

    rewrite_checkpoint(ctx, reopen)
    report = ctx.runtime.recover()
    assert report.restored is True
    assert any("receipt for non-terminal task" in reason for reason in report.reasons)


def test_unknown_operation_state_is_reported(tmp_path):
    ctx = executing(tmp_path)
    ctx.store._db.execute("UPDATE operations SET state='WEIRD' WHERE op_id='op-ingest'")
    ctx.store._db.commit()
    report = ctx.runtime.recover()
    assert report.restored is True
    assert any("unknown state" in reason for reason in report.reasons)
    assert "op-ingest" in report.incomplete_operations


def test_committed_operation_newer_than_the_checkpoint_is_reported(tmp_path):
    ctx = executing(tmp_path)
    loaded = ctx.store.load_runtime_checkpoint(ctx.cycle_id)
    ctx.store._db.execute("UPDATE operations SET prepare_seq=? WHERE op_id='op-ingest'",
                          (loaded["journal_seq"] + 100,))
    ctx.store._db.commit()
    report = ctx.runtime.recover()
    assert report.restored is True
    assert any("newer than the durable checkpoint" in reason for reason in report.reasons)


def test_stale_applied_operation_is_not_finalized(tmp_path):
    ctx = executing(tmp_path)
    ctx.store.prepare_operation(ctx.cycle_id, "op-ghost", "noop", {"a": 1})
    ctx.store.apply_operation("op-ghost", {"revision": 999})
    report = ctx.runtime.recover()
    assert report.restored is True
    assert "op-ghost" in report.incomplete_operations
    assert "op-ghost" not in report.committed_operations
    assert report.needs_reconciliation is True


def test_prepared_operation_is_never_replayed(tmp_path):
    ctx = executing(tmp_path)
    ctx.store.prepare_operation(ctx.cycle_id, "op-open", "dispatch_task", {"task_id": "task-1"})
    before = ctx.state.snapshot()
    report = ctx.runtime.recover()
    assert "op-open" in report.incomplete_operations
    assert ctx.state.snapshot().checkpoint.to_dict() == before.checkpoint.to_dict()
    assert ctx.scheduler.snapshot()["task-1"]["status"] == "SUCCEEDED"


def test_scheduler_restore_rejects_an_active_task_with_unmet_dependencies():
    from brain.task_orchestrator import AgentScheduler, SchedulerError, TaskSpec
    scheduler = AgentScheduler(max_parallel=2)
    scheduler.add_tasks([TaskSpec("a", "first"), TaskSpec("b", "second", dependencies=("a",))])
    with pytest.raises(SchedulerError):
        scheduler.restore_from_snapshot({
            "a": {"status": "QUEUED", "assignment_id": None, "agent_id": None, "outcome": ""},
            "b": {"status": "RUNNING", "assignment_id": "as-1", "agent_id": "ag", "outcome": ""},
        })


def test_dependency_violation_is_reported(tmp_path):
    ctx = executing(tmp_path)

    def degrade(payload):
        state = payload["checkpoint"]["state"]
        state["task_specs"].append({
            "task_id": "task-gate", "description": "unfinished gate",
            "dependencies": [], "required_capabilities": [], "priority": 0})
        for spec in state["task_specs"]:
            if spec["task_id"] == "task-1":
                spec["dependencies"] = ["task-gate"]
        state["dispatch_assignments"].append({
            "task_id": "task-gate", "coordinator_id": "coord",
            "agent_id": "agent-a", "assignment_id": "assignment-gate",
            "status": "QUEUED"})

    rewrite_checkpoint(ctx, degrade)
    report = ctx.runtime.recover()
    assert report.restored is True
    assert any("unsatisfied dependencies" in reason for reason in report.reasons)


def test_recovery_is_idempotent(tmp_path):
    ctx = executing(tmp_path)
    first = ctx.runtime.recover()
    second = ctx.runtime.recover()
    fields = ("restored", "cycle_id", "status", "revision", "checkpoint_journal_seq",
              "committed_operations", "aborted_operations", "incomplete_operations",
              "needs_reconciliation", "reasons")
    assert tuple(getattr(first, name) for name in fields) == \
        tuple(getattr(second, name) for name in fields)
    assert first.restored_state.snapshot().checkpoint.to_dict() == \
        second.restored_state.snapshot().checkpoint.to_dict()


def test_recovery_builds_an_independent_scheduler(tmp_path):
    ctx = executing(tmp_path)
    report = ctx.runtime.recover()
    assert report.restored is True
    assert report.restored_scheduler is not None
    assert report.restored_scheduler is not ctx.scheduler
    assert report.restored_scheduler.snapshot()["task-1"]["status"] == "SUCCEEDED"


def test_recovery_of_a_healthy_cycle_is_consistent(tmp_path):
    ctx = executing(tmp_path)
    ctx.runtime.verify(op_id="op-verify")
    from runtime_harness import criteria
    ctx.runtime.reflect(criteria(), op_id="op-reflect")
    ctx.runtime.complete(op_id="op-complete")
    report = ctx.runtime.recover()
    assert report.restored is True
    assert report.needs_reconciliation is False
    assert report.reasons == ()
    assert report.status is CycleStatus.COMPLETED
    check = check_invariants(state=report.restored_state,
                             scheduler=report.restored_scheduler,
                             budget=report.restored_budget,
                             evidence=report.restored_evidence)
    assert check.consistent, check.issues
