"""Adversarial integration sequences A-H against the composed runtime.

Every scenario runs only local components; agents are registry descriptors and no
model or external process is executed.
"""
import pytest

from brain.budget_manager import BudgetLimits, BudgetManager
from brain.contracts import CycleStatus, EvidenceRecord, EvidenceStatus
from brain.cycle_runtime import RuntimeTransactionError
from brain.runtime_invariants import check_invariants
from brain.task_orchestrator import TaskSpec

from runtime_harness import (build_runtime, criteria, evidence_record, reserve,
                             start, success_result, to_delegating, to_planning)


def audit(ctx):
    report = check_invariants(state=ctx.state, scheduler=ctx.scheduler,
                              budget=ctx.budget, evidence=ctx.evidence,
                              store=ctx.store)
    assert report.consistent, report.issues
    return report


def executing(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    dispatched = reserve(ctx.runtime)
    start(ctx.runtime, dispatched.payload["assignment_id"])
    return ctx, dispatched


def reflected(tmp_path):
    ctx, _ = executing(tmp_path)
    evidence_record(ctx.evidence)
    ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    ctx.runtime.verify(op_id="op-verify")
    ctx.runtime.reflect(criteria(), op_id="op-reflect")
    return ctx


# -- A. dispatch -----------------------------------------------------------

def test_a_dispatch_outside_delegating_is_rejected_without_side_effects(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_planning(ctx.runtime)
    before = ctx.budget.snapshot()
    with pytest.raises(RuntimeError):
        reserve(ctx.runtime)
    assert ctx.state.status is CycleStatus.PLANNING
    assert ctx.state.snapshot().checkpoint.state.get("dispatch_assignments", []) == []
    assert ctx.budget.snapshot() == before
    audit(ctx)


def test_a_dispatch_unknown_task_is_rejected(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    with pytest.raises(RuntimeTransactionError):
        reserve(ctx.runtime, task_id="task-404")
    assert ctx.state.snapshot().checkpoint.state.get("dispatch_assignments", []) == []
    audit(ctx)


def test_a_double_dispatch_creates_no_second_assignment(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    first = reserve(ctx.runtime)
    with pytest.raises(RuntimeError):
        reserve(ctx.runtime, op_id="op-dispatch-2")
    records = ctx.state.snapshot().checkpoint.state["dispatch_assignments"]
    assert len(records) == 1
    assert records[0]["assignment_id"] == first.payload["assignment_id"]
    audit(ctx)


# -- B. start --------------------------------------------------------------

def test_b_start_without_dispatch_record_is_rejected(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    with pytest.raises(RuntimeTransactionError):
        start(ctx.runtime, "assignment-does-not-exist")
    assert ctx.state.status is CycleStatus.DELEGATING
    assert ctx.state.snapshot().checkpoint.state.get("execution_started_assignment_ids", []) == []
    audit(ctx)


def test_b_start_twice_keeps_one_start_record(tmp_path):
    ctx, dispatched = executing(tmp_path)
    assignment_id = dispatched.payload["assignment_id"]
    with pytest.raises(RuntimeTransactionError):
        start(ctx.runtime, assignment_id, op_id="op-start-again")
    started = ctx.state.snapshot().checkpoint.state["execution_started_assignment_ids"]
    assert started == [assignment_id]
    audit(ctx)


def test_b_start_requires_scheduler_precondition_before_state_change(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    dispatched = reserve(ctx.runtime)
    assignment_id = dispatched.payload["assignment_id"]
    # Drift the scheduler so the assignment is no longer ASSIGNED.
    ctx.scheduler.cancel("task-1")
    with pytest.raises(RuntimeTransactionError):
        start(ctx.runtime, assignment_id)
    # No owner was mutated: still DELEGATING and nothing recorded as started.
    assert ctx.state.status is CycleStatus.DELEGATING
    assert ctx.state.snapshot().checkpoint.state.get("execution_started_assignment_ids", []) == []


def test_b_start_rejects_a_dispatch_record_that_disagrees_with_the_scheduler(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    dispatched = reserve(ctx.runtime)
    assignment_id = dispatched.payload["assignment_id"]
    records = ctx.state.snapshot().checkpoint.state["dispatch_assignments"]
    tampered = [dict(record) for record in records]
    tampered[0]["agent_id"] = "agent-impostor"
    ctx.state.update_state({"dispatch_assignments": tampered})
    with pytest.raises(RuntimeTransactionError):
        start(ctx.runtime, assignment_id)
    assert ctx.state.status is CycleStatus.DELEGATING
    assert ctx.scheduler.snapshot()["task-1"]["status"] == "ASSIGNED"


# -- C. ingestion ----------------------------------------------------------

def test_c_ingestion_before_start_is_rejected(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    reserve(ctx.runtime)
    evidence_record(ctx.evidence)
    with pytest.raises(RuntimeTransactionError):
        ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    assert ctx.state.snapshot().checkpoint.state.get("agent_results", []) == []
    audit(ctx)


def test_c_ingestion_unknown_task_is_rejected(tmp_path):
    ctx, _ = executing(tmp_path)
    evidence_record(ctx.evidence)
    with pytest.raises(RuntimeTransactionError):
        ctx.runtime.ingest_result(success_result(task_id="task-404"), op_id="op-ingest")
    assert ctx.state.snapshot().checkpoint.state.get("agent_results", []) == []
    audit(ctx)


def test_c_ingestion_requires_executing(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    evidence_record(ctx.evidence)
    with pytest.raises(RuntimeTransactionError):
        ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    audit(ctx)


# -- D. duplicate result ---------------------------------------------------

def test_d_replaying_the_same_op_id_is_idempotent(tmp_path):
    ctx, _ = executing(tmp_path)
    evidence_record(ctx.evidence)
    first = ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    replay = ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    assert replay.replayed is True
    assert replay.payload == first.payload
    receipts = ctx.state.snapshot().checkpoint.state["agent_results"]
    assert len(receipts) == 1
    audit(ctx)


def test_d_a_second_result_for_the_same_task_is_rejected_without_mutation(tmp_path):
    ctx, _ = executing(tmp_path)
    evidence_record(ctx.evidence)
    ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    before = ctx.state.snapshot()
    second = ctx.runtime.ingest_result(success_result(), op_id="op-ingest-2")
    assert second.payload["accepted"] is False
    assert "duplicate" in second.payload["reason"]
    after = ctx.state.snapshot()
    assert after.checkpoint.to_dict() == before.checkpoint.to_dict()
    assert len(after.checkpoint.state["agent_results"]) == 1
    audit(ctx)


# -- E. budget -------------------------------------------------------------

def test_e_budget_exhaustion_blocks_dispatch_and_leaves_no_reservation(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    ctx.budget.usage.steps = ctx.budget.limits.max_steps
    with pytest.raises(Exception):
        reserve(ctx.runtime)
    assert ctx.state.snapshot().checkpoint.state.get("dispatch_assignments", []) == []
    assert ctx.scheduler.snapshot()["task-1"]["status"] == "QUEUED"
    assert ctx.budget.usage.steps == ctx.budget.limits.max_steps
    audit(ctx)


def test_e_runtime_refuses_a_scheduler_with_a_different_budget(tmp_path):
    ctx = build_runtime(tmp_path, attach_budget=False)
    other = BudgetManager(BudgetLimits())
    ctx.scheduler.budget = other
    from brain.cycle_runtime import CycleRuntime
    with pytest.raises(ValueError):
        CycleRuntime(ctx.state, ctx.scheduler, ctx.store,
                     budget=BudgetManager(BudgetLimits()), evidence=ctx.evidence,
                     agents=ctx.agents, coordinators=ctx.coordinators)


# -- F. checkpoint / evidence drift ---------------------------------------

def test_f_expired_evidence_cannot_satisfy_verification(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    evidence_record(ctx.evidence, expires_at=1)
    dispatched = reserve(ctx.runtime)
    start(ctx.runtime, dispatched.payload["assignment_id"])
    ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    ctx.runtime.verify(op_id="op-verify")
    reflected = ctx.runtime.reflect(criteria(), op_id="op-reflect")
    assert reflected.payload["verification_complete"] is False
    completed = ctx.runtime.complete(op_id="op-complete")
    assert completed.payload["completed"] is False
    assert ctx.state.status is CycleStatus.REFLECTING
    audit(ctx)


def test_f_evidence_downgraded_after_reflection_blocks_completion(tmp_path):
    ctx = reflected(tmp_path)
    ctx.evidence.update_status("ev-1", EvidenceStatus.UNVERIFIED)
    completed = ctx.runtime.complete(op_id="op-complete")
    assert completed.payload["completed"] is False
    assert "no longer supported" in completed.payload["reason"]
    assert ctx.state.status is CycleStatus.REFLECTING
    audit(ctx)


def test_f_evidence_expiring_after_reflection_blocks_completion(tmp_path):
    ctx = reflected(tmp_path)
    ctx.evidence.add(EvidenceRecord("ev-1", "local-note", EvidenceStatus.SUPPORTED,
                                     excerpt="local evidence", expires_at=1), replace=True)
    completed = ctx.runtime.complete(op_id="op-complete")
    assert completed.payload["completed"] is False
    assert "expired" in completed.payload["reason"]
    audit(ctx)


def test_f_work_reopened_after_reflection_blocks_completion(tmp_path):
    ctx = reflected(tmp_path)
    ctx.scheduler.add_tasks([TaskSpec("task-2", "late work",
                                      required_capabilities=("research",))])
    completed = ctx.runtime.complete(op_id="op-complete")
    assert completed.payload["completed"] is False
    assert "still active" in completed.payload["reason"]
    # The scheduler was deliberately drifted, so full consistency is not
    # claimed here; completion must still refuse to hide the active work.


# -- G. completion ---------------------------------------------------------

def test_g_raw_transitions_cannot_skip_gates(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_planning(ctx.runtime)
    ctx.runtime.transition(CycleStatus.DELEGATING, op_id="op-delegating")
    for target in (CycleStatus.VERIFYING, CycleStatus.REFLECTING, CycleStatus.COMPLETED):
        with pytest.raises(RuntimeError):
            ctx.runtime.transition(target, op_id=f"op-raw-{target.value.lower()}")
    assert ctx.state.status is CycleStatus.DELEGATING


def test_g_completion_without_reflection_is_rejected(tmp_path):
    ctx, _ = executing(tmp_path)
    evidence_record(ctx.evidence)
    ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    ctx.runtime.verify(op_id="op-verify")
    with pytest.raises(RuntimeError):
        ctx.runtime.complete(op_id="op-complete")
    assert ctx.state.status is CycleStatus.VERIFYING


def test_g_verify_refuses_while_execution_is_unfinished(tmp_path):
    ctx, _ = executing(tmp_path)
    verdict = ctx.runtime.verify(op_id="op-verify")
    assert verdict.payload["entered"] is False
    assert ctx.state.status is CycleStatus.EXECUTING
    assert verdict.payload["unfinished"] == ["task-1"]
    audit(ctx)


def test_g_completion_without_evidence_store_is_rejected(tmp_path):
    ctx = reflected(tmp_path)
    ctx.runtime.evidence = None
    with pytest.raises(RuntimeError):
        ctx.runtime.complete(op_id="op-complete")
    assert ctx.state.status is CycleStatus.REFLECTING


# -- H. concurrency / journal ---------------------------------------------

def test_h_two_connections_append_a_single_valid_chain(tmp_path):
    from brain.local_event_store import LocalEventStore
    path = str(tmp_path / "shared.db")
    first = LocalEventStore(path)
    second = LocalEventStore(path)
    first.append("cycle-1", "note", {"n": 1})
    second.append("cycle-1", "note", {"n": 2})
    first.append("cycle-1", "note", {"n": 3})
    assert first.verify() is True
    events = first.events(cycle_id="cycle-1")
    assert [e["payload"]["n"] for e in events] == [1, 2, 3]
    assert [e["seq"] for e in events] == [1, 2, 3]


def test_h_operator_mutation_is_reported_by_the_auditor(tmp_path):
    ctx = reflected(tmp_path)
    payload = ctx.state.snapshot().checkpoint.state
    ctx.state.update_state({"agent_results": payload["agent_results"] + payload["agent_results"]})
    report = check_invariants(state=ctx.state, scheduler=ctx.scheduler,
                              evidence=ctx.evidence, store=ctx.store)
    assert "DUPLICATE_RECEIPT" in report.codes
