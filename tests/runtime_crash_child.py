"""Real subprocess used by the durability suite to die at a chosen boundary.

Usage: python runtime_crash_child.py <db-path> <point> <calls-path>

The child bootstraps a durable cycle (initialize → plan → delegate → dispatch →
start → ingest one result), then performs one action and terminates with
``os._exit`` before any interpreter cleanup. That is an abrupt process
termination, not a simulated exception and not a power loss.

Every simulated external worker call appends a line to <calls-path>, so the
parent can prove recovery never repeated that work.
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from pathlib import Path

from brain.task_orchestrator import TaskSpec
from runtime_harness import (build_runtime, evidence_record, reserve, start,
                             success_result, to_delegating)


def mark(path, label):
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(label + "\n")


def bootstrap(db_path, calls_path):
    db_path = Path(db_path)
    ctx = build_runtime(db_path.parent, name=db_path.name)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime, tasks=[
        TaskSpec("task-1", "collect primary facts", required_capabilities=("research",)),
        TaskSpec("task-2", "collect secondary facts", required_capabilities=("research",)),
        TaskSpec("task-3", "collect follow-up facts", required_capabilities=("research",)),
    ])
    first = reserve(ctx.runtime, "task-1", op_id="op-dispatch-1")
    mark(calls_path, "dispatch task-1")
    second = reserve(ctx.runtime, "task-2", op_id="op-dispatch-2")
    mark(calls_path, "dispatch task-2")
    start(ctx.runtime, first.payload["assignment_id"], op_id="op-start-1")
    mark(calls_path, "start task-1")
    start(ctx.runtime, second.payload["assignment_id"], op_id="op-start-2")
    mark(calls_path, "start task-2")
    evidence_record(ctx.evidence)
    ctx.runtime.ingest_result(success_result("task-1"), op_id="op-ingest-1")
    mark(calls_path, "ingest task-1")
    return ctx


def main():
    db_path, point, calls_path = sys.argv[1], sys.argv[2], sys.argv[3]
    ctx = bootstrap(db_path, calls_path)
    cycle_id = ctx.cycle_id

    if point == "prepared":
        ctx.store.prepare_operation(cycle_id, "op-crash", "checkpoint", {})
    elif point == "applied":
        ctx.store.prepare_operation(cycle_id, "op-crash", "checkpoint", {})
        ctx.store.apply_operation("op-crash", {"revision": ctx.state.revision})
    elif point == "bundle_persist":
        payload = {"evidence_id": "ev-crash", "source": "child", "status": "SUPPORTED",
                   "excerpt": "never committed", "captured_at": 1.0,
                   "expires_at": None, "metadata": {}}
        ctx.store._db.execute("BEGIN IMMEDIATE")
        ctx.store._append_evidence_tx(cycle_id, {"ev-crash": payload})
    elif point == "kill_open_transaction":
        ctx.store._db.execute("BEGIN IMMEDIATE")
        ctx.store._append_tx(cycle_id, "note", {"crashed": True})
        Path(sys.argv[4]).write_text("ready", encoding="utf-8")
        while True:
            time.sleep(0.1)
    elif point == "scheduler_assignment":
        ctx.runtime._persist_snapshot = lambda **_kwargs: os._exit(9)
        ctx.runtime.dispatch_task("task-3", op_id="op-crash")
    elif point == "before_commit":
        ctx.store.commit_operation = lambda *_a, **_k: os._exit(9)
        ctx.runtime.checkpoint(op_id="op-crash")
    elif point == "ingestion":
        ctx.store.commit_operation = lambda *_a, **_k: os._exit(9)
        ctx.runtime.ingest_result(success_result("task-2"), op_id="op-ingest-2")
        mark(calls_path, "ingest task-2")
    elif point == "recovery_finalize":
        original = ctx.store.commit_operation

        def refuse(*_args, **_kwargs):
            raise RuntimeError("simulated commit failure")

        ctx.store.commit_operation = refuse
        try:
            ctx.runtime.checkpoint(op_id="op-applied")
        except Exception:
            pass
        ctx.store.commit_operation = lambda *_a, **_k: os._exit(9)
        ctx.runtime.recover()
    elif point == "reconciliation":
        ctx.runtime.reconcile()
    else:
        raise SystemExit(f"unknown point: {point}")

    os._exit(9)


if __name__ == "__main__":
    main()
