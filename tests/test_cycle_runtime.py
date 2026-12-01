"""Deterministic end-to-end and failure-injection tests for CycleRuntime."""
import json
import sqlite3

import pytest

from brain.agent_protocol import AgentDescriptor, AgentRegistry
from brain.budget_manager import BudgetLimits, BudgetManager
from brain.cognitive_state_manager import CognitiveStateManager
from brain.contracts import AgentResult, Claim, CycleStatus, EvidenceRecord, EvidenceStatus
from brain.coordinator_registry import CoordinatorDescriptor, CoordinatorRegistry
from brain.cycle_runtime import (CycleRuntime, PartialEffectError,
                                 RuntimeTransactionError)
from brain.evidence_store import EvidenceStore
from brain.evidence_validator import EvidenceValidator
from brain.local_event_store import (LocalEventStore, OperationConflict,
                                     OperationStateError)
from brain.recovery_manager import RecoveryManager
from brain.task_orchestrator import AgentScheduler, TaskSpec


def build(tmp_path, *, name="events.db", max_parallel=2):
    store = LocalEventStore(str(tmp_path / name))
    state = CognitiveStateManager.create("cycle-1", "deliver bounded work")
    scheduler = AgentScheduler(max_parallel=max_parallel)
    budget = BudgetManager(BudgetLimits(max_steps=64, max_calls=64, max_tokens=10000))
    evidence = EvidenceStore()
    agents = AgentRegistry()
    agents.register(AgentDescriptor("agent-a", "researcher", ("research",)))
    coordinators = CoordinatorRegistry()
    coordinators.register(CoordinatorDescriptor("coord", "research", ("research",)))
    runtime = CycleRuntime(
        state, scheduler, store, budget=budget, evidence=evidence,
        validator=EvidenceValidator(evidence), agents=agents, coordinators=coordinators)
    return runtime, store, state, scheduler, evidence


def advance_to_planning(runtime):
    for step, op in ((CycleStatus.UNDERSTANDING, "op-understanding"),
                     (CycleStatus.REASONING, "op-reasoning"),
                     (CycleStatus.PLANNING, "op-planning")):
        runtime.transition(step, op_id=op)


def prepare_execution(runtime):
    advance_to_planning(runtime)
    runtime.register_tasks(
        [TaskSpec("task-1", "collect facts", required_capabilities=("research",))],
        op_id="op-register")
    runtime.transition(CycleStatus.DELEGATING, op_id="op-delegating")
    dispatched = runtime.dispatch_task("task-1", op_id="op-dispatch")
    started = runtime.start_assignment(dispatched.payload["assignment_id"],
                                       op_id="op-start")
    return started


def success_result():
    return AgentResult(agent_id="agent-a", task_id="task-1", status="success",
                       claims=[Claim("fact confirmed", ["ev-1"])],
                       evidence_refs=["ev-1"])


def supported_evidence(evidence):
    evidence.add(EvidenceRecord("ev-1", "local-note", EvidenceStatus.SUPPORTED,
                                excerpt="fact confirmed in local note"))


def test_full_cycle_is_journaled_and_completed(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    started = prepare_execution(runtime)
    assert state.status is CycleStatus.EXECUTING
    assert started.payload["status"] == "RUNNING"

    supported_evidence(evidence)
    ingested = runtime.ingest_result(success_result(), op_id="op-ingest")
    assert ingested.payload["accepted"] is True
    assert ingested.payload["scheduler_status"] == "SUCCEEDED"

    verified = runtime.verify(op_id="op-verifying")
    assert verified.payload["entered"] is True
    reflected = runtime.reflect(
        [{"id": "c1", "description": "fact delivered",
          "evidence_refs": ["ev-1"], "agent_result_ids": ["task-1"]}],
        op_id="op-reflect")
    assert reflected.payload["entered"] is True
    assert reflected.payload["verification_complete"] is True

    completed = runtime.complete(op_id="op-complete")
    assert completed.payload["completed"] is True
    assert state.status is CycleStatus.COMPLETED

    store.verify()
    ops = store.operations(cycle_id="cycle-1")
    assert ops and all(op["state"] == "COMMITTED" for op in ops)
    prepared = [e for e in store.events(cycle_id="cycle-1")
                if e["event_type"] == "operation_prepared"]
    committed = [e for e in store.events(cycle_id="cycle-1")
                 if e["event_type"] == "operation_committed"]
    assert len(prepared) == len(ops) == len(committed)
    assert state.snapshot().checkpoint.state["agent_results"][0]["task_id"] == "task-1"
    store.close()


def test_replaying_committed_operations_is_side_effect_free(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    prepare_execution(runtime)
    supported_evidence(evidence)
    first = runtime.ingest_result(success_result(), op_id="op-ingest")
    revision = state.revision
    events = len(store.events(cycle_id="cycle-1"))

    replay = runtime.ingest_result(success_result(), op_id="op-ingest")
    assert replay.replayed is True
    assert replay.payload == first.payload
    assert state.revision == revision
    assert len(store.events(cycle_id="cycle-1")) == events
    assert len(state.snapshot().checkpoint.state["agent_results"]) == 1
    store.close()


def test_operation_id_reuse_with_different_request_conflicts(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    advance_to_planning(runtime)
    runtime.register_tasks([TaskSpec("task-1", "first")], op_id="op-register")
    with pytest.raises(OperationConflict):
        runtime.register_tasks([TaskSpec("task-2", "second")], op_id="op-register")
    assert [t["task_id"] for t in state.snapshot().checkpoint.state["task_specs"]] == ["task-1"]
    store.close()


def test_illegal_transition_leaves_no_intent(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    before = len(store.events(cycle_id="cycle-1"))
    with pytest.raises(Exception):
        runtime.transition(CycleStatus.REASONING, op_id="op-bad")  # illegal skip
    assert state.status is CycleStatus.CREATED
    assert not [e for e in store.events(cycle_id="cycle-1")
                if e["event_type"] == "lifecycle_transition"]
    assert store.get_operation("op-bad")["state"] == "ABORTED"
    assert len(store.events(cycle_id="cycle-1")) > before
    store.close()


def test_mutation_failure_aborts_without_state_change(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    advance_to_planning(runtime)
    original = scheduler.add_tasks

    def explode(tasks):
        raise RuntimeError("forced registration failure")

    scheduler.add_tasks = explode
    with pytest.raises(RuntimeError, match="forced"):
        runtime.register_tasks([TaskSpec("task-1", "x")], op_id="op-register")
    scheduler.add_tasks = original
    assert store.get_operation("op-register")["state"] == "ABORTED"
    assert "task_specs" not in state.snapshot().checkpoint.state
    report = runtime.recover()
    assert report.restored is True
    assert report.needs_reconciliation is False
    store.close()


def test_persistence_failure_leaves_operation_applied(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    runtime.transition(CycleStatus.UNDERSTANDING, op_id="op-u")

    def explode():
        raise RuntimeError("disk full")

    runtime._persist_snapshot = explode
    with pytest.raises(RuntimeTransactionError, match="reconciliation required"):
        runtime.transition(CycleStatus.REASONING, op_id="op-r")
    assert store.get_operation("op-r")["state"] == "APPLIED"
    report = runtime.recover()
    assert report.needs_reconciliation is True
    assert "op-r" in report.incomplete_operations
    assert report.restored is True
    # The durable snapshot still reflects the last committed revision.
    assert report.status is CycleStatus.UNDERSTANDING
    store.close()


def test_prepared_operation_is_incomplete_not_fact(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    store.prepare_operation("cycle-1", "op-ghost", "dispatch_task", {"task_id": "task-1"})
    report = runtime.recover()
    assert report.needs_reconciliation is True
    assert report.incomplete_operations == ("op-ghost",)
    assert any("never applied" in reason for reason in report.reasons)
    assert store.get_operation("op-ghost")["state"] == "PREPARED"
    store.close()


def test_recovery_restores_state_revision_and_scheduler(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    started = prepare_execution(runtime)
    expected_revision = state.revision
    expected_assignment = started.payload["assignment_id"]

    report = runtime.recover()
    assert report.restored is True
    assert report.needs_reconciliation is False
    assert report.status is CycleStatus.EXECUTING
    assert report.revision == expected_revision
    assert report.restored_state.status is CycleStatus.EXECUTING
    assert "op-start" in report.committed_operations

    rebuilt = CycleRuntime.build_scheduler_from_state(report.restored_state,
                                                      max_parallel=2)
    snapshot = rebuilt.snapshot()
    assert snapshot["task-1"]["status"] == "RUNNING"
    assert snapshot["task-1"]["assignment_id"] == expected_assignment
    store.close()


def test_corrupted_runtime_checkpoint_is_rejected(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    runtime.transition(CycleStatus.UNDERSTANDING, op_id="op-u")
    store.close()

    db = sqlite3.connect(str(tmp_path / "events.db"))
    payload = json.loads(db.execute(
        "SELECT payload FROM runtime_checkpoints WHERE cycle_id=?", ("cycle-1",)).fetchone()[0])
    payload["checkpoint"]["cycle_id"] = "other-cycle"
    db.execute("UPDATE runtime_checkpoints SET payload=? WHERE cycle_id=?",
               (json.dumps(payload), "cycle-1"))
    db.commit()
    db.close()

    reopened = LocalEventStore(str(tmp_path / "events.db"))
    fresh = CognitiveStateManager.create("cycle-1", "goal")
    runtime2 = CycleRuntime(fresh, AgentScheduler(max_parallel=2), reopened)
    report = runtime2.recover()
    assert report.restored is False
    assert report.needs_reconciliation is True
    assert any("invalid" in reason or "integrity" in reason for reason in report.reasons)
    reopened.close()


def test_recovery_without_checkpoint_fails_closed(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    report = runtime.recover()
    assert report.restored is False
    assert "missing" in report.reasons[0]
    store.close()


def test_recovery_manager_ignores_envelope_events_but_reports_open_operations(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    runtime.transition(CycleStatus.UNDERSTANDING, op_id="op-u")
    result = RecoveryManager().recover(store, "cycle-1")
    assert result["needs_reconciliation"] is False
    assert result["open_operations"] == ()

    store.prepare_operation("cycle-1", "op-open", "dispatch_task", {"task_id": "task-1"})
    result = RecoveryManager().recover(store, "cycle-1")
    assert result["needs_reconciliation"] is True
    assert result["open_operations"] == ("op-open",)
    store.close()


def test_aborted_operation_cannot_be_reused(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    advance_to_planning(runtime)
    store.prepare_operation("cycle-1", "op-x", "noop", {"a": 1})
    store.abort_operation("op-x", "test abort")
    with pytest.raises(OperationStateError):
        store.prepare_operation("cycle-1", "op-x", "noop", {"a": 1})
    store.close()


def test_transition_cannot_bypass_verified_completion(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    advance_to_planning(runtime)
    with pytest.raises(RuntimeError, match="complete"):
        runtime.transition(CycleStatus.COMPLETED, op_id="op-bypass",
                           success_criteria_met=True, verification_passed=True)
    with pytest.raises(RuntimeError, match="reflect"):
        runtime.transition(CycleStatus.REFLECTING, op_id="op-skip")
    assert state.status is CycleStatus.PLANNING
    assert store.get_operation("op-bypass") is None
    store.close()


def test_committed_operation_newer_than_checkpoint_is_divergence(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    stale = store.load_runtime_checkpoint("cycle-1")
    runtime.transition(CycleStatus.UNDERSTANDING, op_id="op-u")

    # Simulate a durable checkpoint that legitimately predates a committed
    # operation (for example, restored from an older backup).
    payload = stale["payload"]
    store._db.execute(
        "UPDATE runtime_checkpoints SET journal_seq=?, payload=?, checksum=? WHERE cycle_id=?",
        (stale["journal_seq"], json.dumps(payload),
         store._checkpoint_checksum(payload, stale["journal_seq"]), "cycle-1"))
    store._db.commit()

    report = runtime.recover()
    assert report.restored is True
    assert report.needs_reconciliation is True
    assert any("newer than the durable checkpoint" in reason for reason in report.reasons)
    store.close()


def test_budget_refund_rejects_over_refund():
    budget = BudgetManager(BudgetLimits(max_steps=5, max_calls=5))
    budget.consume(steps=1, calls=1)
    budget.refund(steps=1, calls=1)
    assert budget.usage.steps == 0 and budget.usage.calls == 0
    with pytest.raises(ValueError):
        budget.refund(steps=1)


def test_crash_after_snapshot_before_commit_is_finalized_by_recovery(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    runtime.transition(CycleStatus.UNDERSTANDING, op_id="op-u")
    original = store.commit_operation

    def crash(*args, **kwargs):
        raise RuntimeError("process died before commit marker")

    store.commit_operation = crash
    with pytest.raises(Exception):
        runtime.transition(CycleStatus.REASONING, op_id="op-r")
    store.commit_operation = original
    assert store.get_operation("op-r")["state"] == "APPLIED"

    report = runtime.recover()
    assert report.restored is True
    assert "op-r" in report.committed_operations
    assert report.needs_reconciliation is False
    assert store.get_operation("op-r")["state"] == "COMMITTED"
    # Recovery is idempotent: a second pass neither duplicates work nor changes
    # the classification.
    events_before = len(store.events(cycle_id="cycle-1"))
    second = runtime.recover()
    assert second.committed_operations == report.committed_operations
    assert second.needs_reconciliation is False
    assert len(store.events(cycle_id="cycle-1")) == events_before
    store.close()


def test_journal_divergence_beyond_checkpoint_requires_reconciliation(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    runtime.initialize()
    runtime.transition(CycleStatus.UNDERSTANDING, op_id="op-u")
    store.append("cycle-1", "state_patch", {"patch": {"unexpected": True}})
    report = runtime.recover()
    assert report.restored is True
    assert report.needs_reconciliation is True
    assert any("advanced beyond" in reason for reason in report.reasons)
    store.close()


def test_checkpoint_validation_detects_duplicates_and_missing_evidence(tmp_path):
    runtime, store, state, scheduler, evidence = build(tmp_path)
    evidence.add(EvidenceRecord("ev-1", "note", EvidenceStatus.SUPPORTED))
    checkpoint = state.snapshot().checkpoint
    checkpoint.evidence_ids = ["ev-1", "ev-missing"]
    checkpoint.state = {
        "task_specs": [
            {"task_id": "task-1", "description": "a"},
            {"task_id": "task-1", "description": "duplicate"},
        ],
        "dispatch_assignments": [
            {"task_id": "task-1", "agent_id": "agent-a", "assignment_id": "assignment-1"},
            {"task_id": "task-1", "agent_id": "agent-a", "assignment_id": "assignment-1"},
        ],
        "agent_results": [
            {"task_id": "task-1", "agent_id": "agent-a", "status": "success"},
            {"task_id": "task-1", "agent_id": "agent-a", "status": "success"},
        ],
    }
    reasons = CycleRuntime._validate_snapshot({"extras": {}}, checkpoint, evidence, None)
    joined = " ".join(reasons)
    assert "duplicate task specification" in joined
    assert "duplicate assignment ID" in joined
    assert "duplicate agent result receipt" in joined
    assert "missing evidence" in joined
    store.close()
