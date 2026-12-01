"""One long deterministic integration scenario with a controlled failure.

The scenario keeps every step local and injected: no agent code and no model is
executed. It exercises registration, two parallel reservations, one compensated
ingestion failure, a retry, verification, reflection and a completion whose
commit crashes before recovery finalizes it.
"""
import pytest

from brain.contracts import CycleStatus
from brain.cycle_runtime import RuntimeTransactionError
from brain.runtime_invariants import check_invariants

from runtime_harness import (build_runtime, criteria, evidence_record,
                             success_result)


def audit(ctx):
    report = check_invariants(state=ctx.state, scheduler=ctx.scheduler,
                              budget=ctx.budget, evidence=ctx.evidence,
                              store=ctx.store)
    assert report.consistent, report.issues
    return report


def test_two_task_cycle_survives_a_compensated_ingestion_and_a_commit_crash(tmp_path):
    from brain.task_orchestrator import TaskSpec

    ctx = build_runtime(tmp_path, max_parallel=2)
    runtime = ctx.runtime
    runtime.initialize()

    for status, op in ((CycleStatus.UNDERSTANDING, "op-understanding"),
                       (CycleStatus.REASONING, "op-reasoning"),
                       (CycleStatus.PLANNING, "op-planning")):
        runtime.transition(status, op_id=op)
    runtime.register_tasks([
        TaskSpec("task-1", "collect primary facts", required_capabilities=("research",)),
        TaskSpec("task-2", "collect secondary facts", required_capabilities=("research",)),
    ], op_id="op-register")
    runtime.transition(CycleStatus.DELEGATING, op_id="op-delegating")

    first = runtime.dispatch_task("task-1", op_id="op-dispatch-1")
    second = runtime.dispatch_task("task-2", op_id="op-dispatch-2")
    runtime.start_assignment(first.payload["assignment_id"], op_id="op-start-1")
    runtime.start_assignment(second.payload["assignment_id"], op_id="op-start-2")
    assert ctx.state.status is CycleStatus.EXECUTING
    audit(ctx)

    evidence_record(ctx.evidence)
    accepted = runtime.ingest_result(success_result("task-1"), op_id="op-ingest-1")
    assert accepted.payload["accepted"] is True

    # Controlled failure: the scheduler commit fails after the receipt write and
    # the receipt is compensated. The task stays RUNNING and no duplicate
    # receipt or committed envelope may survive.
    original_finish = ctx.scheduler.finish
    ctx.scheduler.finish = lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("simulated"))
    failed = runtime.ingest_result(success_result("task-2"), op_id="op-ingest-2")
    ctx.scheduler.finish = original_finish
    assert failed.payload["accepted"] is False
    assert "compensation succeeded" in failed.payload["reason"]
    assert ctx.scheduler.snapshot()["task-2"]["status"] == "RUNNING"
    assert [r["task_id"] for r in ctx.state.snapshot().checkpoint.state["agent_results"]] == ["task-1"]
    types = [event["event_type"] for event in ctx.store.events(cycle_id=ctx.cycle_id)]
    assert "result_commit_aborted" in types
    assert "result_commit_committed" in types  # from the first, accepted result
    audit(ctx)

    retried = runtime.ingest_result(success_result("task-2"), op_id="op-ingest-3")
    assert retried.payload["accepted"] is True
    assert ctx.scheduler.snapshot()["task-2"]["status"] == "SUCCEEDED"
    audit(ctx)

    verified = runtime.verify(op_id="op-verify")
    assert verified.payload["entered"] is True
    reflected = runtime.reflect(criteria(("task-1", "task-2")), op_id="op-reflect")
    assert reflected.payload["verification_complete"] is True
    audit(ctx)

    # Controlled failure at the final commit boundary: the owners and durable
    # checkpoint advanced, but the terminal operation marker did not.
    original_commit = ctx.store.commit_operation
    ctx.store.commit_operation = lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("simulated"))
    with pytest.raises(Exception):
        runtime.complete(op_id="op-complete")
    ctx.store.commit_operation = original_commit
    assert ctx.state.status is CycleStatus.COMPLETED

    recovered = runtime.recover()
    assert recovered.restored is True
    assert recovered.status is CycleStatus.COMPLETED
    assert "op-complete" in recovered.committed_operations
    assert recovered.needs_reconciliation is False
    assert recovered.reasons == ()
    audit(ctx)

    restored = recovered.restored_state.snapshot()
    assert restored.checkpoint.state["verification_summary"]["verification_complete"] is True
    assert restored.checkpoint.status is CycleStatus.COMPLETED
    assert recovered.restored_scheduler is not None
    assert all(record["status"] == "SUCCEEDED"
               for record in recovered.restored_scheduler.snapshot().values())
