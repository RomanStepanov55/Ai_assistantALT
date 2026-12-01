"""The invariant auditor must be silent on a healthy system and loud on drift."""
import pytest

from brain.contracts import CycleStatus, EvidenceRecord, EvidenceStatus
from brain.evidence_store import EvidenceStore
from brain.runtime_invariants import check_invariants

from runtime_harness import (build_runtime, criteria, evidence_record, reserve,
                             start, success_result, to_delegating)


def healthy(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    dispatched = reserve(ctx.runtime)
    start(ctx.runtime, dispatched.payload["assignment_id"])
    evidence_record(ctx.evidence)
    ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    ctx.runtime.verify(op_id="op-verify")
    ctx.runtime.reflect(criteria(), op_id="op-reflect")
    ctx.runtime.complete(op_id="op-complete")
    return ctx


def audit(ctx):
    return check_invariants(state=ctx.state, scheduler=ctx.scheduler,
                            budget=ctx.budget, evidence=ctx.evidence, store=ctx.store)


def test_fully_completed_cycle_is_consistent(tmp_path):
    ctx = healthy(tmp_path)
    report = audit(ctx)
    assert report.consistent, report.issues


def test_completed_cycle_without_summary_is_flagged(tmp_path):
    ctx = healthy(tmp_path)
    ctx.state.update_state({"verification_summary": None})
    report = audit(ctx)
    assert "COMPLETED_WITHOUT_SUMMARY" in report.codes


def test_scheduler_state_divergence_is_flagged(tmp_path):
    from brain.task_orchestrator import TaskStatus
    ctx = healthy(tmp_path)
    ctx.scheduler._tasks["task-1"].status = TaskStatus.QUEUED
    report = audit(ctx)
    assert "SCHEDULER_STATE_MISMATCH" in report.codes


def test_budget_overrun_is_flagged(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    ctx.budget.usage.steps = ctx.budget.limits.max_steps + 1
    report = audit(ctx)
    assert "BUDGET_OVERRUN" in report.codes


def test_duplicate_result_receipt_is_flagged(tmp_path):
    ctx = healthy(tmp_path)
    payload = ctx.state.snapshot().checkpoint.state
    receipt = dict(payload["agent_results"][0])
    ctx.state.update_state({"agent_results": payload["agent_results"] + [receipt]})
    report = audit(ctx)
    assert "DUPLICATE_RECEIPT" in report.codes


def test_missing_checkpoint_evidence_is_flagged(tmp_path):
    ctx = healthy(tmp_path)
    # The checkpoint declares a reference the evidence owner cannot resolve.
    ctx.state.set_evidence_ids(["ev-1"])
    report = check_invariants(state=ctx.state, evidence=EvidenceStore())
    assert "MISSING_EVIDENCE" in report.codes


def test_auditor_rejects_wrong_types(tmp_path):
    ctx = build_runtime(tmp_path)
    with pytest.raises(TypeError):
        check_invariants(state=object())
    with pytest.raises(TypeError):
        check_invariants(state=ctx.state, scheduler=object())


def test_auditor_does_not_mutate_owners(tmp_path):
    ctx = healthy(tmp_path)
    before_state = ctx.state.snapshot()
    before_ops = ctx.store.operations(cycle_id=ctx.cycle_id)
    audit(ctx)
    after_state = ctx.state.snapshot()
    assert before_state.revision == after_state.revision
    assert before_state.checkpoint.to_dict() == after_state.checkpoint.to_dict()
    assert before_ops == ctx.store.operations(cycle_id=ctx.cycle_id)
