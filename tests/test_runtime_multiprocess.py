"""Real multi-process and abrupt-termination tests for ACA 2.0 durability.

Scope: one SQLite database on one host, reached by several processes. This is
the only multi-process configuration the runtime supports; nothing here claims
distributed atomicity or multi-host behaviour.
"""
import subprocess
import sys
import time
from pathlib import Path

import pytest

from brain.local_event_store import LocalEventStore

from runtime_harness import build_runtime

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"


def wait_for(path, timeout=30.0):
    deadline = time.time() + timeout
    while not Path(path).exists():
        if time.time() > deadline:
            raise AssertionError(f"timed out waiting for {path}")
        time.sleep(0.02)


def run_child(script, *args, timeout=90):
    return subprocess.run(
        [sys.executable, str(TESTS / script), *[str(arg) for arg in args]],
        cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)


def crash(tmp_path, point, calls, *, extra=()):
    db = tmp_path / "events.db"
    completed = run_child("runtime_crash_child.py", db, point, calls, *extra)
    assert completed.returncode == 9, completed.stderr
    return db


def recover(tmp_path):
    ctx = build_runtime(tmp_path)
    report = ctx.runtime.recover()
    assert ctx.store.verify() is True
    return ctx, report


def calls_count(path):
    return len(Path(path).read_text(encoding="utf-8").splitlines())


# -- compare-and-swap between real processes -------------------------------

def test_two_processes_cannot_both_overwrite_the_same_checkpoint(tmp_path):
    db = str(tmp_path / "shared.db")
    seed = LocalEventStore(db)
    seed.save_runtime_checkpoint(
        "cycle-1", checkpoint={"cycle_id": "cycle-1", "status": "PLANNING",
                               "goal": "seed"}, revision=0)
    seed.close()

    ready_a, ready_b = tmp_path / "ready-a", tmp_path / "ready-b"
    go = tmp_path / "go"
    child = str(TESTS / "runtime_cas_child.py")
    a = subprocess.Popen([sys.executable, child, db, "cycle-1", str(ready_a),
                          str(go), "1"], cwd=str(ROOT),
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    wait_for(ready_a)
    b = subprocess.Popen([sys.executable, child, db, "cycle-1", str(ready_b),
                          str(go), "2"], cwd=str(ROOT),
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    wait_for(ready_b)
    # Both children have now read generation 1; release them together.
    assert (ready_a.read_text() + ready_b.read_text()) == "11"
    go.write_text("go", encoding="utf-8")
    a.communicate(timeout=90)
    b.communicate(timeout=90)

    assert sorted([a.returncode, b.returncode]) == [0, 3]
    check = LocalEventStore(db)
    assert check.checkpoint_generation("cycle-1") == 2
    loaded = check.load_runtime_checkpoint("cycle-1")
    assert loaded["payload"]["revision"] in {1, 2}
    assert check.verify() is True
    check.close()


# -- interruption matrix ---------------------------------------------------

@pytest.mark.parametrize("point", [
    "prepared",
    "applied",
    "bundle_persist",
    "scheduler_assignment",
    "before_commit",
    "ingestion",
    "recovery_finalize",
    "reconciliation",
])
def test_abrupt_process_death_preserves_a_recoverable_state(tmp_path, point):
    calls = tmp_path / "calls.txt"
    db = crash(tmp_path, point, calls)
    before = calls_count(calls)

    ctx, report = recover(tmp_path)
    assert report.restored is True
    # Recovery performed no simulated external work.
    assert calls_count(calls) == before

    if point == "prepared":
        assert "op-crash" in report.incomplete_operations
        assert ctx.store.get_operation("op-crash")["state"] == "PREPARED"
        assert report.needs_reconciliation is True
    elif point == "applied":
        assert "op-crash" in report.incomplete_operations
        assert ctx.store.get_operation("op-crash")["state"] == "APPLIED"
        assert report.needs_reconciliation is True
    elif point == "bundle_persist":
        assert "ev-crash" not in ctx.store.load_evidence("cycle-1")
        assert report.needs_reconciliation is False
        assert report.reasons == ()
    elif point == "scheduler_assignment":
        # The checkpoint predates the reservation, so the interrupted effect is
        # not silently adopted; the live child's scheduler is gone with it.
        assert report.restored_scheduler.snapshot()["task-3"]["status"] == "QUEUED"
        assert "op-crash" in report.incomplete_operations
        assert report.needs_reconciliation is True
    elif point == "before_commit":
        assert "op-crash" in report.committed_operations
        assert report.needs_reconciliation is False
        assert report.reasons == ()
    elif point == "ingestion":
        assert "op-ingest-2" in report.committed_operations
        receipts = [entry for entry in
                    report.restored_state.snapshot().checkpoint.state["agent_results"]
                    if entry["task_id"] == "task-2"]
        assert len(receipts) == 1
        assert report.restored_scheduler.snapshot()["task-2"]["status"] == "SUCCEEDED"
        assert report.needs_reconciliation is False
    elif point == "recovery_finalize":
        assert "op-applied" in report.committed_operations
        markers = [event for event in ctx.store.events(cycle_id="cycle-1")
                   if event["event_type"] == "operation_committed"
                   and event["payload"]["op_id"] == "op-applied"]
        assert len(markers) == 1
        assert report.needs_reconciliation is False
    elif point == "reconciliation":
        assert "op-crash" not in [op["op_id"] for op in
                                  ctx.store.operations(cycle_id="cycle-1")]
        assert report.needs_reconciliation is False
    ctx.store.close()


def test_os_level_kill_mid_transaction_leaves_no_partial_rows(tmp_path):
    calls = tmp_path / "calls.txt"
    ready = tmp_path / "open"
    db = tmp_path / "events.db"
    proc = subprocess.Popen(
        [sys.executable, str(TESTS / "runtime_crash_child.py"), str(db),
         "kill_open_transaction", str(calls), str(ready)],
        cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        wait_for(ready, timeout=60)
        proc.kill()
        proc.communicate(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()

    assert proc.returncode != 0
    store = LocalEventStore(str(db))
    assert store.verify() is True
    assert not any(event["payload"].get("crashed")
                   for event in store.events(cycle_id="cycle-1"))
    report = build_runtime(tmp_path).runtime.recover()
    assert report.restored is True
    assert report.needs_reconciliation is False
    store.close()
