"""Fault injection at every multi-wave boundary.

Each fault is a *simulated exception* raised inside one component. A real
process crash (SIGKILL, power loss) is not reproduced here: the tests only cover
the exception path, and the durable checkpoint plus operation journal are what
make that path recoverable.

No test performs destructive filesystem work: ``tmp_path`` is a fresh pytest
directory and no file is deleted.
"""
import pytest

from brain.cycle_runtime import RuntimeTransactionError
from brain.task_orchestrator import SchedulerError, TaskSpec, TaskStatus

from runtime_harness import (build_runtime, evidence_record, success_result,
                             to_delegating)


def boundary(ctx):
    return {
        "revision": ctx.state.revision,
        "checkpoint": ctx.state.snapshot().checkpoint.to_dict(),
        "events": len(ctx.store.events(cycle_id=ctx.cycle_id)),
        "operations": [(op["op_id"], op["state"]) for op in
                       ctx.store.operations(cycle_id=ctx.cycle_id)],
        "scheduler": ctx.scheduler.snapshot(),
        "steps": ctx.budget.usage.steps,
        "calls": ctx.budget.usage.calls,
    }


def dag_context(tmp_path, *, max_parallel=2, limits=None):
    ctx = build_runtime(tmp_path, max_parallel=max_parallel, limits=limits)
    ctx.runtime.initialize()
    tasks = [
        TaskSpec("a", "first", required_capabilities=("research",)),
        TaskSpec("b", "second", required_capabilities=("research",)),
        TaskSpec("c", "after a", dependencies=("a",),
                 required_capabilities=("research",)),
        TaskSpec("d", "after b", dependencies=("b",),
                 required_capabilities=("research",)),
    ]
    to_delegating(ctx.runtime, tasks)
    evidence_record(ctx.evidence)
    return ctx, tasks


def test_reservation_compensation_releases_the_task_for_a_retry(tmp_path, monkeypatch):
    ctx, _ = dag_context(tmp_path)
    before_steps = ctx.budget.usage.steps
    original = ctx.state.update_state

    def explode(*args, **kwargs):
        raise RuntimeError("simulated cycle-state update failure")

    monkeypatch.setattr(ctx.state, "update_state", explode)
    with pytest.raises(RuntimeError, match="simulated cycle-state"):
        ctx.runtime.dispatch_task("a", op_id="op-dispatch-a")
    assert ctx.store.get_operation("op-dispatch-a")["state"] == "ABORTED"
    # The reservation was released, not cancelled: nothing blocks the retry and
    # the consumed budget was refunded.
    assert ctx.scheduler.status("a") is TaskStatus.QUEUED
    assert ctx.scheduler.snapshot()["a"]["assignment_id"] is None
    assert ctx.scheduler.status("c") is TaskStatus.QUEUED
    assert ctx.budget.usage.steps == before_steps
    assert "dispatch_assignments" not in ctx.state.snapshot().checkpoint.state

    monkeypatch.setattr(ctx.state, "update_state", original)
    retried = ctx.runtime.dispatch_task("a", op_id="op-dispatch-a-retry")
    assert retried.payload["task_id"] == "a"
    assert ctx.scheduler.status("a") is TaskStatus.ASSIGNED
    assert ctx.budget.usage.steps == before_steps + 1


def test_wave_discovery_failure_does_not_mutate_anything(tmp_path, monkeypatch):
    ctx, _ = dag_context(tmp_path)
    before = boundary(ctx)

    def explode():
        raise RuntimeError("simulated wave discovery failure")

    monkeypatch.setattr(ctx.runtime, "next_wave", explode)
    with pytest.raises(RuntimeError, match="wave discovery"):
        ctx.runtime.dispatch_wave()
    assert boundary(ctx) == before
    assert all(op["kind"] != "dispatch_task"
               for op in ctx.store.operations(cycle_id=ctx.cycle_id))


def test_next_wave_planning_failure_at_the_scheduler_does_not_mutate(tmp_path, monkeypatch):
    ctx, _ = dag_context(tmp_path)
    before = boundary(ctx)

    def explode():
        raise SchedulerError("simulated dependency graph failure")

    monkeypatch.setattr(ctx.scheduler, "dependency_waves", explode)
    with pytest.raises(SchedulerError):
        ctx.runtime.next_wave()
    assert boundary(ctx) == before


def test_reservation_failure_mid_wave_keeps_earlier_reservations(tmp_path):
    ctx, _ = dag_context(tmp_path)
    original = ctx.runtime.dispatch_task

    def fail_second(task_id, *, op_id):
        if task_id == "b":
            raise RuntimeTransactionError("simulated reservation boundary failure")
        return original(task_id, op_id=op_id)

    ctx.runtime.dispatch_task = fail_second
    report = ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    assert [task_id for task_id, _ in report.dispatched] == ["a"]
    assert [task_id for task_id, _ in report.failed] == ["b"]
    assert "simulated reservation boundary failure" in report.failed[0][1]
    # The failed reservation stopped the wave; nothing after it was attempted.
    assert ctx.scheduler.status("a") is TaskStatus.ASSIGNED
    assert ctx.scheduler.status("b") is TaskStatus.QUEUED
    assert ctx.store.get_operation("op-wave1-a")["state"] == "COMMITTED"
    assert "op-wave1-b" not in [op["op_id"] for op in
                                ctx.store.operations(cycle_id=ctx.cycle_id)]

    ctx.runtime.dispatch_task = original
    retry = ctx.runtime.dispatch_wave(op_prefix="op-wave1-retry")
    # The in-flight barrier still holds while "a" is only ASSIGNED: the retry
    # reports no failure but also does not start a new wave.
    assert retry.dispatched == () and retry.failed == ()
    assert "in flight" in retry.wave.reason
    assert ctx.scheduler.status("b") is TaskStatus.QUEUED

    ctx.runtime.start_wave(op_prefix="op-start1")
    ctx.runtime.ingest_result(success_result("a"), op_id="op-ingest-a")
    assert ctx.runtime.next_wave().ready_task_ids == ("b", "c")
    final = ctx.runtime.dispatch_wave(op_prefix="op-wave2")
    assert [task_id for task_id, _ in final.dispatched] == ["b", "c"]


def test_start_failure_mid_wave_leaves_later_reservations_recoverable(tmp_path):
    ctx, _ = dag_context(tmp_path)
    ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    original = ctx.runtime.start_assignment

    def fail_b(assignment_id, *, op_id):
        if assignment_id == "assignment-2":
            raise RuntimeTransactionError("simulated start boundary failure")
        return original(assignment_id, op_id=op_id)

    ctx.runtime.start_assignment = fail_b
    report = ctx.runtime.start_wave(op_prefix="op-start1")
    assert [task_id for task_id, _ in report.started] == ["a"]
    assert [task_id for task_id, _ in report.failed] == ["b"]
    assert ctx.scheduler.status("a") is TaskStatus.RUNNING
    assert ctx.scheduler.status("b") is TaskStatus.ASSIGNED
    started = ctx.state.snapshot().checkpoint.state["execution_started_assignment_ids"]
    assert started == ["assignment-1"]

    ctx.runtime.start_assignment = original
    retry = ctx.runtime.start_wave(op_prefix="op-start1-retry")
    assert [task_id for task_id, _ in retry.started] == ["b"]
    assert ctx.scheduler.status("b") is TaskStatus.RUNNING


def test_ingestion_mutation_failure_aborts_without_touching_owners(tmp_path, monkeypatch):
    ctx, _ = dag_context(tmp_path)
    ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    ctx.runtime.start_wave(op_prefix="op-start1")
    before = boundary(ctx)
    state_before = ctx.state.snapshot().checkpoint.to_dict()

    def explode(*args, **kwargs):
        raise RuntimeError("simulated ingestion failure before any mutation")

    monkeypatch.setattr("brain.cycle_runtime.ingest_agent_result", explode)
    with pytest.raises(RuntimeError, match="simulated ingestion"):
        ctx.runtime.ingest_result(success_result("a"), op_id="op-ingest-a")
    # Only the durable ABORTED marker was added; no owner changed.
    assert ctx.state.snapshot().checkpoint.to_dict() == state_before
    assert ctx.scheduler.snapshot() == before["scheduler"]
    assert (ctx.budget.usage.steps, ctx.budget.usage.calls) == (before["steps"],
                                                               before["calls"])
    assert ctx.store.get_operation("op-ingest-a")["state"] == "ABORTED"
    assert ctx.scheduler.status("a") is TaskStatus.RUNNING


def test_scheduler_completion_failure_is_compensated_and_retryable(tmp_path, monkeypatch):
    ctx, _ = dag_context(tmp_path)
    ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    ctx.runtime.start_wave(op_prefix="op-start1")
    original = ctx.scheduler.finish

    def explode(*args, **kwargs):
        raise RuntimeError("simulated scheduler completion failure")

    monkeypatch.setattr(ctx.scheduler, "finish", explode)
    report = ctx.runtime.ingest_result(success_result("a"), op_id="op-ingest-a")
    assert report.payload["accepted"] is False
    assert "scheduler commit failed" in report.payload["reason"]
    assert report.payload["needs_reconciliation"] is False
    assert ctx.scheduler.status("a") is TaskStatus.RUNNING
    state = ctx.state.snapshot().checkpoint.state
    assert not [item for item in state.get("agent_results", [])
                if item["task_id"] == "a"]

    monkeypatch.setattr(ctx.scheduler, "finish", original)
    retried = ctx.runtime.ingest_result(success_result("a"), op_id="op-ingest-a-retry")
    assert retried.payload["accepted"] is True
    assert ctx.scheduler.status("a") is TaskStatus.SUCCEEDED


def test_checkpoint_persistence_failure_at_reservation_requires_reconciliation(tmp_path, monkeypatch):
    ctx, _ = dag_context(tmp_path)
    before = boundary(ctx)

    def explode(*args, **kwargs):
        raise RuntimeError("simulated checkpoint persistence failure")

    monkeypatch.setattr(ctx.store, "save_runtime_checkpoint", explode)
    with pytest.raises(RuntimeTransactionError, match="durable persistence failed"):
        ctx.runtime.dispatch_task("a", op_id="op-dispatch-a")
    assert ctx.store.get_operation("op-dispatch-a")["state"] == "APPLIED"
    # The live owners moved; the durable checkpoint did not.
    assert ctx.scheduler.status("a") is TaskStatus.ASSIGNED
    assert ctx.budget.usage.steps == before["steps"] + 1

    recovered = ctx.runtime.recover()
    assert recovered.restored is True
    assert recovered.needs_reconciliation is True
    assert "op-dispatch-a" in recovered.incomplete_operations
    assert "op-dispatch-a" not in recovered.committed_operations
    # Recovery rebuilt from the last durable snapshot: the reservation that was
    # never durably recorded is absent, and nothing re-ran it.
    assert recovered.restored_scheduler.status("a") is TaskStatus.QUEUED
    assert recovered.restored_scheduler.snapshot()["a"]["assignment_id"] is None
    assert ctx.scheduler.snapshot()["a"]["status"] == "ASSIGNED"  # live owner untouched


def test_journal_commit_failure_at_reservation_is_finalized_by_recovery(tmp_path, monkeypatch):
    ctx, _ = dag_context(tmp_path)
    original = ctx.store.commit_operation

    def explode(*args, **kwargs):
        raise RuntimeError("simulated commit marker failure")

    monkeypatch.setattr(ctx.store, "commit_operation", explode)
    with pytest.raises(RuntimeTransactionError, match="commit marker"):
        ctx.runtime.dispatch_task("a", op_id="op-dispatch-a")
    assert ctx.store.get_operation("op-dispatch-a")["state"] == "APPLIED"
    assignment = ctx.scheduler.snapshot()["a"]["assignment_id"]
    assert assignment == "assignment-1"

    monkeypatch.setattr(ctx.store, "commit_operation", original)
    recovered = ctx.runtime.recover()
    assert recovered.restored is True
    assert "op-dispatch-a" in recovered.committed_operations
    assert recovered.needs_reconciliation is False, recovered.reasons
    restored = recovered.restored_scheduler
    assert restored.status("a") is TaskStatus.ASSIGNED
    assert restored.snapshot()["a"]["assignment_id"] == assignment
    assert restored.snapshot()["c"]["status"] == "QUEUED"
    # Exactly one reservation was consumed; recovery finalized a marker only.
    assert ctx.budget.usage.steps == 1


def test_a_failing_finalization_during_recovery_stays_open(tmp_path, monkeypatch):
    ctx, _ = dag_context(tmp_path)
    original = ctx.store.commit_operation
    ctx.store.commit_operation = lambda *_a, **_k: (_ for _ in ()).throw(
        RuntimeError("simulated marker failure"))
    with pytest.raises(RuntimeTransactionError):
        ctx.runtime.dispatch_task("a", op_id="op-dispatch-a")
    ctx.store.commit_operation = original
    before = ctx.store.get_operation("op-dispatch-a")

    def explode(*args, **kwargs):
        raise RuntimeError("simulated finalization failure")

    # Finalization is itself a durable write: if it fails, recovery must report
    # that instead of pretending the operation was finalized.
    monkeypatch.setattr(ctx.store, "commit_operation", explode)
    report = ctx.runtime.recover()
    assert report.restored is True
    assert report.needs_reconciliation is True
    assert "op-dispatch-a" in report.incomplete_operations
    assert "op-dispatch-a" not in report.committed_operations
    assert any("could not be finalized" in reason for reason in report.reasons)
    assert ctx.store.get_operation("op-dispatch-a") == before


def test_recovery_with_unreadable_checkpoint_refuses_speculation(tmp_path, monkeypatch):
    ctx, _ = dag_context(tmp_path)
    ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    before = boundary(ctx)

    def explode():
        raise RuntimeError("simulated journal integrity failure")

    monkeypatch.setattr(ctx.store, "verify", explode)
    report = ctx.runtime.recover()
    assert report.restored is False
    assert report.needs_reconciliation is True
    assert "journal integrity check failed" in report.reasons[0]
    assert boundary(ctx) == before


def test_recovery_with_unreadable_operation_log_is_conservative(tmp_path, monkeypatch):
    ctx, _ = dag_context(tmp_path)
    ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    ctx.runtime.start_wave(op_prefix="op-start1")

    def explode(*args, **kwargs):
        raise RuntimeError("simulated unreadable operation log")

    monkeypatch.setattr(ctx.store, "operations", explode)
    report = ctx.runtime.recover()
    assert report.restored is True
    assert report.needs_reconciliation is True
    assert any("operation log is unreadable" in reason for reason in report.reasons)
    # Reconstruction still reflects the durable checkpoint, and no task was
    # started, finished or re-dispatched by recovery.
    snapshot = report.restored_scheduler.snapshot()
    assert snapshot["a"]["status"] == "RUNNING"
    assert snapshot["b"]["status"] == "RUNNING"
    assert snapshot["c"]["status"] == "QUEUED"


def test_a_third_wave_is_not_planned_while_a_middle_wave_is_active(tmp_path):
    ctx, _ = dag_context(tmp_path)
    ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    ctx.runtime.start_wave(op_prefix="op-start1")
    ctx.runtime.ingest_result(success_result("a"), op_id="op-ingest-a")
    assert ctx.runtime.next_wave().dispatchable is False

    ctx.runtime.ingest_result(success_result("b"), op_id="op-ingest-b")
    assert ctx.runtime.next_wave().ready_task_ids == ("c", "d")
    ctx.runtime.dispatch_wave(op_prefix="op-wave2")
    before = boundary(ctx)
    # C and D are both assigned but not yet terminal: the wave barrier holds.
    assert ctx.runtime.next_wave().dispatchable is False
    assert boundary(ctx) == before


def test_unresolved_dependency_is_never_silently_dropped(tmp_path):
    ctx, _ = dag_context(tmp_path)
    ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    ctx.runtime.start_wave(op_prefix="op-start1")
    before = boundary(ctx)
    # A is RUNNING, so C's dependency is not satisfied. The low-level dispatch
    # refuses rather than dropping the dependency to make C runnable.
    with pytest.raises(RuntimeError, match="dependencies are not satisfied"):
        ctx.runtime.dispatch_task("c", op_id="op-dispatch-c-early")
    assert ctx.scheduler.status("c") is TaskStatus.QUEUED
    assert ctx.store.get_operation("op-dispatch-c-early")["state"] == "ABORTED"
    # Only the durable ABORTED marker was added; the owners are unchanged.
    assert ctx.state.snapshot().checkpoint.to_dict() == before["checkpoint"]
    assert ctx.scheduler.snapshot() == before["scheduler"]
