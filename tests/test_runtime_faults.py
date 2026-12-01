"""Fault injection at every protocol boundary.

All faults are simulated in-process exceptions except the last two tests, which
use a real SQLite write lock and a real subprocess killed before commit. None of
these tests claims distributed atomicity or multi-host behaviour.
"""
import subprocess
import sys
from pathlib import Path

import pytest

from brain.contracts import CycleStatus
from brain.cycle_runtime import RuntimeTransactionError
from brain.local_event_store import LocalEventStore
from brain.runtime_invariants import check_invariants

from runtime_harness import build_runtime, evidence_record, reserve, start, success_result, to_delegating


def crash(*_args, **_kwargs):
    raise sqlite3_operational_error()


def sqlite3_operational_error():
    import sqlite3
    return sqlite3.OperationalError("simulated durable-store failure")


def executing(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    dispatched = reserve(ctx.runtime)
    start(ctx.runtime, dispatched.payload["assignment_id"])
    return ctx


def event_types(ctx):
    return [event["event_type"] for event in ctx.store.events(cycle_id=ctx.cycle_id)]


def test_prepare_failure_leaves_no_operation_and_no_mutation(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    ctx.store.prepare_operation = crash
    with pytest.raises(Exception):
        ctx.runtime.transition(CycleStatus.UNDERSTANDING, op_id="op-x")
    ctx.store.prepare_operation = LocalEventStore.prepare_operation.__get__(ctx.store)
    assert ctx.state.status is CycleStatus.CREATED
    assert [op for op in ctx.store.operations(cycle_id=ctx.cycle_id)
            if op["op_id"] == "op-x"] == []


def test_apply_failure_leaves_a_prepared_operation_for_recovery(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    import sqlite3
    original = ctx.store.apply_operation
    ctx.store.apply_operation = crash
    with pytest.raises(RuntimeTransactionError) as caught:
        ctx.runtime.transition(CycleStatus.UNDERSTANDING, op_id="op-x")
    ctx.store.apply_operation = original
    assert "durable persistence failed" in str(caught.value)
    ops = [op for op in ctx.store.operations(cycle_id=ctx.cycle_id)
           if op["op_id"] == "op-x"]
    assert [op["state"] for op in ops] == ["PREPARED"]
    report = ctx.runtime.recover()
    assert "op-x" in report.incomplete_operations
    assert report.needs_reconciliation is True


def test_checkpoint_failure_leaves_an_applied_operation_behind_the_anchor(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    original = ctx.store.save_runtime_checkpoint
    ctx.store.save_runtime_checkpoint = crash
    with pytest.raises(RuntimeTransactionError):
        ctx.runtime.transition(CycleStatus.UNDERSTANDING, op_id="op-x")
    ctx.store.save_runtime_checkpoint = original
    ops = [op for op in ctx.store.operations(cycle_id=ctx.cycle_id)
           if op["op_id"] == "op-x"]
    assert [op["state"] for op in ops] == ["APPLIED"]
    report = ctx.runtime.recover()
    assert "op-x" in report.incomplete_operations
    assert report.needs_reconciliation is True
    assert report.reasons


def test_commit_failure_is_finalized_by_recovery(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    original = ctx.store.commit_operation
    ctx.store.commit_operation = crash
    with pytest.raises(Exception):
        ctx.runtime.transition(CycleStatus.UNDERSTANDING, op_id="op-x")
    ctx.store.commit_operation = original
    ops = [op for op in ctx.store.operations(cycle_id=ctx.cycle_id)
           if op["op_id"] == "op-x"]
    assert [op["state"] for op in ops] == ["APPLIED"]
    report = ctx.runtime.recover()
    assert "op-x" in report.committed_operations
    assert "op-x" not in report.incomplete_operations
    assert report.needs_reconciliation is False


def test_journal_failure_after_state_change_is_a_partial_effect(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    original = ctx.runtime.journal.transition
    ctx.runtime.journal.transition = crash
    with pytest.raises(RuntimeTransactionError) as caught:
        ctx.runtime.transition(CycleStatus.UNDERSTANDING, op_id="op-x")
    ctx.runtime.journal.transition = original
    assert "reconciliation required" in str(caught.value)
    ops = [op for op in ctx.store.operations(cycle_id=ctx.cycle_id)
           if op["op_id"] == "op-x"]
    assert [op["state"] for op in ops] == ["APPLIED"]
    assert ops[0]["result"]["needs_reconciliation"] is True
    report = ctx.runtime.recover()
    assert report.needs_reconciliation is True
    assert "op-x" in report.incomplete_operations


def test_receipt_write_failure_closes_the_result_envelope(tmp_path):
    ctx = executing(tmp_path)
    evidence_record(ctx.evidence)
    original = ctx.state.update_state

    def reject(_patch, **_kwargs):
        raise RuntimeError("simulated revision conflict")

    ctx.state.update_state = reject
    with pytest.raises(RuntimeError):
        ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    ctx.state.update_state = original

    assert ctx.state.snapshot().checkpoint.state.get("agent_results", []) == []
    types = event_types(ctx)
    assert types.count("result_commit_prepared") == 1
    assert "result_commit_aborted" in types
    assert "result_commit_committed" not in types
    prepared = types.index("result_commit_prepared")
    assert "result_commit_aborted" in types[prepared:]
    ops = ctx.store.operations(cycle_id=ctx.cycle_id)
    assert ops[-1]["state"] == "ABORTED"
    report = check_invariants(state=ctx.state, scheduler=ctx.scheduler,
                              budget=ctx.budget, evidence=ctx.evidence, store=ctx.store)
    assert report.consistent, report.issues


def test_scheduler_commit_failure_compensates_the_receipt(tmp_path):
    ctx = executing(tmp_path)
    evidence_record(ctx.evidence)
    original_finish = ctx.scheduler.finish
    ctx.scheduler.finish = crash
    report = ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    ctx.scheduler.finish = original_finish
    assert report.payload["accepted"] is False
    assert "compensation succeeded" in report.payload["reason"]
    assert ctx.state.snapshot().checkpoint.state.get("agent_results", []) == []
    assert ctx.scheduler.snapshot()["task-1"]["status"] == "RUNNING"
    types = event_types(ctx)
    assert "result_commit_aborted" in types
    assert "result_commit_committed" not in types


def test_recovery_without_a_runtime_checkpoint_refuses_speculation(tmp_path):
    ctx = build_runtime(tmp_path)
    # No initialize(): the journal exists but nothing durable anchors a state.
    ctx.store.append(ctx.cycle_id, "note", {"orphan": True})
    report = ctx.runtime.recover()
    assert report.restored is False
    assert "runtime checkpoint is missing" in report.reasons[0]


def test_recovery_rejects_a_tampered_journal(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    ctx.store._db.execute("UPDATE events SET payload='{}' WHERE seq=1")
    ctx.store._db.commit()
    report = ctx.runtime.recover()
    assert report.restored is False
    assert "journal integrity check failed" in report.reasons[0]


def test_real_subprocess_interruption_rolls_back_the_open_append(tmp_path):
    """A process killed before commit must not leave a partial journal row."""
    db_path = str(tmp_path / "crash.db")
    LocalEventStore(db_path).append("cycle-1", "note", {"committed": True})
    script = tmp_path / "crash_child.py"
    script.write_text(
        "import os, sys\n"
        "sys.path.insert(0, r'%s')\n"
        "from brain.local_event_store import LocalEventStore\n"
        "store = LocalEventStore(sys.argv[1])\n"
        "store._db.execute('BEGIN IMMEDIATE')\n"
        "store._append_tx('cycle-1', 'note', {'crashed': True})\n"
        "os._exit(9)\n" % str(Path(__file__).resolve().parents[1])
    )
    completed = subprocess.run([sys.executable, str(script), db_path],
                               cwd=str(Path(__file__).resolve().parents[1]),
                               capture_output=True, timeout=60)
    assert completed.returncode == 9
    reopened = LocalEventStore(db_path)
    assert reopened.verify() is True
    events = reopened.events(cycle_id="cycle-1")
    assert [event["payload"] for event in events] == [{"committed": True}]
