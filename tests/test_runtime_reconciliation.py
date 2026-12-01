"""Bounded journal/checkpoint reconciliation.

Every case is deterministic and local. Reconciliation is read-only: the tests
assert both its classification and that no owner, journal or checkpoint moved.
"""
import pytest

from brain.budget_manager import BudgetLimits
from brain.contracts import CycleCheckpoint, CycleStatus
from brain.runtime_reconciliation import (DIVERGED, FINALIZE, IGNORE,
                                          MANUAL_REVIEW, OK, PENDING,
                                          reconcile)
from brain.task_orchestrator import TaskSpec, TaskStatus

from runtime_harness import (build_runtime, criteria, evidence_record, reserve,
                             start, success_result, to_delegating)


def boundary(ctx):
    """A cheap fingerprint of every durable owner reconciliation must not touch."""
    return {
        "revision": ctx.state.revision,
        "checkpoint": ctx.state.snapshot().checkpoint.to_dict(),
        "events": len(ctx.store.events(cycle_id=ctx.cycle_id)),
        "operations": [(op["op_id"], op["state"]) for op in
                       ctx.store.operations(cycle_id=ctx.cycle_id)],
        "scheduler": ctx.scheduler.snapshot(),
    }


def resave(ctx, *, checkpoint=None, extras_patch=None):
    """Persist a checkpoint variant without moving the live owners."""
    loaded = ctx.store.load_runtime_checkpoint(ctx.cycle_id)
    checkpoint = checkpoint or loaded["payload"]["checkpoint"]
    extras = dict(loaded["payload"]["extras"])
    extras.update(extras_patch or {})
    ctx.store.save_runtime_checkpoint(
        ctx.cycle_id, checkpoint=checkpoint,
        revision=loaded["payload"]["revision"], extras=extras)


def completed_context(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    evidence_record(ctx.evidence)
    report = reserve(ctx.runtime)
    start(ctx.runtime, report.payload["assignment_id"])
    ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    ctx.runtime.verify(op_id="op-verify")
    ctx.runtime.reflect(criteria(), op_id="op-reflect")
    ctx.runtime.complete(op_id="op-complete")
    assert ctx.state.status is CycleStatus.COMPLETED
    return ctx


def test_healthy_completed_cycle_is_safe_and_unanimous(tmp_path):
    ctx = completed_context(tmp_path)
    before = boundary(ctx)
    report = ctx.runtime.reconcile()
    assert boundary(ctx) == before

    assert report.safe is True
    assert report.requires_reconciliation is False
    assert report.issues == ()
    assert set(report.verdicts.values()) <= {OK, PENDING}
    assert report.manual_review == ()
    # Every committed operation is classified and none needs a decision.
    assert report.candidates
    assert all(candidate.action in {IGNORE, FINALIZE} for candidate in report.candidates)
    assert report.pending_finalization == ()
    assert report.checkpoint_revision == report.state_revision == ctx.state.revision
    assert report.journal_anchor is not None


def test_reconciliation_after_each_wave_is_safe(tmp_path):
    ctx = build_runtime(tmp_path, max_parallel=2)
    ctx.runtime.initialize()
    tasks = [
        TaskSpec("a", "first", required_capabilities=("research",)),
        TaskSpec("b", "second", dependencies=("a",),
                 required_capabilities=("research",)),
    ]
    to_delegating(ctx.runtime, tasks)
    evidence_record(ctx.evidence)
    ctx.runtime.dispatch_wave(op_prefix="op-w1-dispatch")
    ctx.runtime.start_wave(op_prefix="op-w1-start")
    ctx.runtime.ingest_result(success_result("a"), op_id="op-ingest-a")
    mid = ctx.runtime.reconcile()
    assert mid.safe is True, mid.issues
    assert mid.manual_review == ()

    ctx.runtime.dispatch_wave(op_prefix="op-w2-dispatch")
    ctx.runtime.start_wave(op_prefix="op-w2-start")
    ctx.runtime.ingest_result(success_result("b"), op_id="op-ingest-b")
    after = ctx.runtime.reconcile()
    assert after.safe is True, after.issues
    assert after.verdicts["lifecycle"] == OK


def test_prepared_but_unapplied_operation_requires_manual_review(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    # An intent exists with no effect. Reconciliation must never suggest a replay.
    ctx.store.prepare_operation(ctx.cycle_id, "op-lost", "dispatch_task",
                                {"task_id": "task-1"})
    report = ctx.runtime.reconcile()
    assert report.safe is False
    assert report.requires_reconciliation is True
    candidate = next(c for c in report.candidates if c.op_id == "op-lost")
    assert candidate.action == MANUAL_REVIEW
    assert "never replay" in candidate.reason
    assert any("prepared but never applied" in issue for issue in report.issues)
    assert report.verdicts["operations"] == DIVERGED


def test_applied_effect_beyond_the_durable_checkpoint_is_not_auto_finalized(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    reserve(ctx.runtime)
    anchor_revision = ctx.state.revision
    # Record an effect that never reached the durable snapshot.
    ctx.store.prepare_operation(ctx.cycle_id, "op-ghost", "dispatch_task",
                                {"task_id": "task-1"})
    ctx.store.apply_operation("op-ghost", {"revision": anchor_revision + 5})
    report = ctx.runtime.reconcile()
    assert report.safe is False
    candidate = next(c for c in report.candidates if c.op_id == "op-ghost")
    assert candidate.action == MANUAL_REVIEW
    assert "not durably snapshotted" in candidate.reason
    assert report.pending_finalization == ()
    # The ghost effect did not silently become a fact.
    assert candidate.action != FINALIZE


def test_applied_effect_inside_the_durable_checkpoint_is_a_finalization_candidate(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    original = ctx.store.commit_operation
    ctx.store.commit_operation = lambda *_a, **_k: (_ for _ in ()).throw(
        RuntimeError("simulated marker crash"))
    with pytest.raises(Exception):
        ctx.runtime.transition(CycleStatus.UNDERSTANDING, op_id="op-u")
    ctx.store.commit_operation = original
    assert ctx.store.get_operation("op-u")["state"] == "APPLIED"

    before = ctx.store.get_operation("op-u")
    report = ctx.runtime.reconcile()
    assert report.pending_finalization == ("op-u",)
    assert report.verdicts["operations"] == PENDING
    # PENDING alone still allows conservative continuation.
    assert report.safe is True
    assert report.requires_reconciliation is False
    # Read-only: the marker is left exactly as found.
    assert ctx.store.get_operation("op-u") == before


def test_journal_tail_beyond_the_checkpoint_diverges(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    ctx.store.append(ctx.cycle_id, "cycle_snapshot_advanced", {"status": "REASONING"})
    report = ctx.runtime.reconcile()
    assert report.verdicts["tail"] == DIVERGED
    assert "journal advanced beyond the durable checkpoint" in report.issues
    assert report.safe is False


def test_live_state_revision_drift_diverges(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    ctx.state.update_state({"note": "unpersisted"}, expected_revision=ctx.state.revision)
    report = ctx.runtime.reconcile()
    assert report.verdicts["state"] == DIVERGED
    assert any("live state revision" in issue for issue in report.issues)
    assert report.safe is False


def test_scheduler_divergence_from_state_is_reported(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    reserve(ctx.runtime)
    # Move only one owner; the durable snapshot still records ASSIGNED.
    ctx.scheduler._tasks["task-1"].status = TaskStatus.CANCELLED
    report = ctx.runtime.reconcile()
    assert report.verdicts["scheduler"] == DIVERGED
    assert any("scheduler CANCELLED vs state ASSIGNED" in issue
               for issue in report.issues)


def test_budget_overflow_in_the_snapshot_diverges(tmp_path):
    ctx = build_runtime(tmp_path, limits=BudgetLimits(max_steps=1, max_calls=1))
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    reserve(ctx.runtime)  # consumes the only allowed step and call
    tainted = ctx.budget.snapshot()
    tainted["usage"]["steps"] = 9
    resave(ctx, extras_patch={"budget": tainted})
    report = ctx.runtime.reconcile()
    assert report.verdicts["budget"] == DIVERGED
    assert any("budget steps usage 9 exceeds 1" in issue for issue in report.issues)


def test_missing_evidence_reference_diverges(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    loaded = ctx.store.load_runtime_checkpoint(ctx.cycle_id)
    body = dict(loaded["payload"]["checkpoint"])
    body["evidence_ids"] = ["ev-ghost"]
    resave(ctx, checkpoint=CycleCheckpoint.from_dict(body).to_dict())
    report = ctx.runtime.reconcile()
    assert report.verdicts["evidence"] == DIVERGED
    assert any("missing evidence" in issue for issue in report.issues)


def test_completed_checkpoint_without_verification_summary_diverges(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    report = reserve(ctx.runtime)
    start(ctx.runtime, report.payload["assignment_id"])
    # Claim COMPLETED while the task is still running and nothing was verified.
    loaded = ctx.store.load_runtime_checkpoint(ctx.cycle_id)
    body = dict(loaded["payload"]["checkpoint"])
    body["status"] = CycleStatus.COMPLETED.value
    resave(ctx, checkpoint=CycleCheckpoint.from_dict(body).to_dict())
    report = ctx.runtime.reconcile()
    assert report.verdicts["lifecycle"] == DIVERGED
    assert any("tasks are not terminal" in issue for issue in report.issues)
    assert any("no verification summary" in issue for issue in report.issues)


def test_unreadable_operation_log_is_unavailable_not_safe(tmp_path):
    ctx = completed_context(tmp_path)

    def explode(*args, **kwargs):
        raise RuntimeError("simulated unreadable journal")

    ctx.store.operations = explode
    report = ctx.runtime.reconcile()
    assert report.verdicts["journal"] == "UNAVAILABLE"
    assert report.safe is False
    assert report.requires_reconciliation is True


def test_reconciliation_rejects_wrong_owner_types(tmp_path):
    ctx = build_runtime(tmp_path)
    with pytest.raises(TypeError):
        reconcile(store="not-a-store", cycle_id=ctx.cycle_id)
    with pytest.raises(ValueError):
        reconcile(store=ctx.store, cycle_id="  ")


def test_missing_runtime_checkpoint_is_unavailable(tmp_path):
    ctx = build_runtime(tmp_path)
    report = reconcile(store=ctx.store, cycle_id=ctx.cycle_id)
    assert report.safe is False
    assert "missing" in report.issues[0]
