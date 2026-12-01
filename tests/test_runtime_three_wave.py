"""Three-wave integration: A+B -> C(dep A)+D(dep B) -> E(dep C,D).

Agents are deterministic injected stubs: they produce local ``AgentResult``
objects and count their invocations. No model, network or external process is
involved. Recovery is exercised in the middle of the scenario to prove that it
records bookkeeping only and never re-runs a task.
"""
import pytest

from brain.agent_protocol import AgentDescriptor
from brain.contracts import AgentResult, Claim, CycleStatus
from brain.coordinator_registry import CoordinatorDescriptor
from brain.cycle_runtime import RuntimeTransactionError
from brain.runtime_invariants import check_invariants
from brain.task_orchestrator import TaskSpec

from runtime_harness import build_runtime, criteria, evidence_record, to_delegating


class DeterministicWorker:
    """Local stand-in for an executor; deterministic and invocation-counted."""

    def __init__(self, failures=()):
        self.failures = set(failures)
        self.calls = []

    def run(self, runtime, task_id):
        record = runtime.scheduler.snapshot()[task_id]
        agent_id = record["agent_id"]
        self.calls.append((task_id, agent_id))
        if task_id in self.failures:
            return AgentResult(agent_id=agent_id, task_id=task_id, status="failed",
                               claims=[], evidence_refs=["ev-1"],
                               errors=["controlled deterministic failure"])
        return AgentResult(agent_id=agent_id, task_id=task_id, status="success",
                           claims=[Claim("fact confirmed", ["ev-1"])],
                           evidence_refs=["ev-1"])


def three_wave_context(tmp_path, *, max_parallel=2):
    ctx = build_runtime(tmp_path, max_parallel=max_parallel)
    ctx.agents.register(AgentDescriptor("agent-b", "synthesizer", ("analysis",)))
    ctx.coordinators.register(
        CoordinatorDescriptor("coord-analysis", "analysis", ("analysis",)))
    ctx.runtime.initialize()
    tasks = [
        TaskSpec("a", "gather alpha", required_capabilities=("research",), priority=2),
        TaskSpec("b", "gather beta", required_capabilities=("research",), priority=1),
        TaskSpec("c", "analyze alpha", dependencies=("a",),
                 required_capabilities=("analysis",)),
        TaskSpec("d", "analyze beta", dependencies=("b",),
                 required_capabilities=("analysis",)),
        TaskSpec("e", "combine analyses", dependencies=("c", "d"),
                 required_capabilities=("analysis",)),
    ]
    to_delegating(ctx.runtime, tasks)
    evidence_record(ctx.evidence)
    return ctx, tasks


def audit(ctx):
    report = check_invariants(state=ctx.state, scheduler=ctx.scheduler,
                              budget=ctx.budget, evidence=ctx.evidence,
                              store=ctx.store)
    assert report.consistent, report.issues
    return report


def run_wave(ctx, worker, prefix):
    dispatched = ctx.runtime.dispatch_wave(op_prefix=f"{prefix}-dispatch")
    assert dispatched.failed == ()
    started = ctx.runtime.start_wave(op_prefix=f"{prefix}-start")
    assert started.failed == ()
    results = []
    for task_id, _ in started.started:
        results.append(ctx.runtime.ingest_result(
            worker.run(ctx, task_id), op_id=f"{prefix}-ingest-{task_id}"))
    audit(ctx)
    return dispatched, started, results


def operation_kinds(ctx):
    return [op["kind"] for op in ctx.store.operations(cycle_id=ctx.cycle_id)]


def test_three_wave_success_routes_each_wave_and_completes(tmp_path):
    ctx, tasks = three_wave_context(tmp_path, max_parallel=2)
    worker = DeterministicWorker()

    first, _, _ = run_wave(ctx, worker, "wave1")
    assert [task_id for task_id, _ in first.dispatched] == ["a", "b"]
    assert ctx.state.status is CycleStatus.EXECUTING

    second, _, _ = run_wave(ctx, worker, "wave2")
    assert [task_id for task_id, _ in second.dispatched] == ["c", "d"]
    assert second.wave.wave_index == 2

    third, _, _ = run_wave(ctx, worker, "wave3")
    assert [task_id for task_id, _ in third.dispatched] == ["e"]
    assert third.wave.wave_index == 3

    assert [task_id for task_id, _ in worker.calls] == ["a", "b", "c", "d", "e"]
    assert [agent for _, agent in worker.calls] == ["agent-a", "agent-a",
                                                    "agent-b", "agent-b", "agent-b"]
    assert ctx.runtime.next_wave().dispatchable is False

    assert ctx.runtime.verify(op_id="op-verify").payload["entered"] is True
    assert ctx.runtime.reflect(criteria(("a", "b", "c", "d", "e")),
                               op_id="op-reflect").payload["verification_complete"] is True
    assert ctx.runtime.complete(op_id="op-complete").payload["completed"] is True
    assert ctx.state.status is CycleStatus.COMPLETED
    audit(ctx)

    kinds = operation_kinds(ctx)
    assert kinds.count("dispatch_task") == 5
    assert kinds.count("start_assignment") == 5
    assert kinds.count("ingest_result") == 5
    records = ctx.state.snapshot().checkpoint.state["dispatch_assignments"]
    assert [record["task_id"] for record in records] == ["a", "b", "c", "d", "e"]
    assert all(record["status"] == "SUCCEEDED" for record in records)


def test_completion_commit_crash_recovers_without_rerun(tmp_path):
    ctx, tasks = three_wave_context(tmp_path)
    worker = DeterministicWorker()
    for prefix in ("wave1", "wave2", "wave3"):
        run_wave(ctx, worker, prefix)
    assert ctx.runtime.verify(op_id="op-verify").payload["entered"] is True
    ctx.runtime.reflect(criteria(("a", "b", "c", "d", "e")), op_id="op-reflect")

    calls_before = list(worker.calls)
    operations_before = len(ctx.store.operations(cycle_id=ctx.cycle_id))
    original_commit = ctx.store.commit_operation
    ctx.store.commit_operation = lambda *_a, **_k: (_ for _ in ()).throw(
        RuntimeError("simulated commit crash"))
    with pytest.raises(RuntimeTransactionError):
        ctx.runtime.complete(op_id="op-complete")
    ctx.store.commit_operation = original_commit
    operations_after_crash = len(ctx.store.operations(cycle_id=ctx.cycle_id))

    recovered = ctx.runtime.recover()
    assert recovered.restored is True
    assert recovered.status is CycleStatus.COMPLETED
    assert "op-complete" in recovered.committed_operations
    assert recovered.needs_reconciliation is False, recovered.reasons
    # Recovery finalized a bookkeeping marker; it never re-ran a task and never
    # created a new operation.
    assert worker.calls == calls_before
    assert len(ctx.store.operations(cycle_id=ctx.cycle_id)) == operations_after_crash
    assert all(record["status"] == "SUCCEEDED"
               for record in recovered.restored_scheduler.snapshot().values())
    assert recovered.restored_state.status is CycleStatus.COMPLETED


def test_failed_middle_wave_blocks_final_wave_and_recovery_does_not_rerun(tmp_path):
    ctx, tasks = three_wave_context(tmp_path)
    worker = DeterministicWorker(failures=("c",))
    run_wave(ctx, worker, "wave1")
    _, started, results = run_wave(ctx, worker, "wave2")
    assert [task_id for task_id, _ in started.started] == ["c", "d"]
    assert results[0].payload["accepted"] is True
    assert results[1].payload["accepted"] is True
    assert ctx.scheduler.status("c").value == "FAILED"
    assert ctx.scheduler.status("e").value == "BLOCKED"

    wave3 = ctx.runtime.next_wave()
    assert wave3.dispatchable is False
    assert wave3.ready_task_ids == ()
    assert "failure propagation" in wave3.reason

    calls_before = list(worker.calls)
    operations_before = len(ctx.store.operations(cycle_id=ctx.cycle_id))
    recovered = ctx.runtime.recover()
    assert recovered.restored is True
    assert recovered.status is CycleStatus.EXECUTING
    restored = recovered.restored_scheduler.snapshot()
    assert restored["a"]["status"] == "SUCCEEDED"
    assert restored["c"]["status"] == "FAILED"
    assert restored["d"]["status"] == "SUCCEEDED"
    assert restored["e"]["status"] == "BLOCKED"
    assert worker.calls == calls_before
    assert len(ctx.store.operations(cycle_id=ctx.cycle_id)) == operations_before
    audit(ctx)

    assert ctx.runtime.verify(op_id="op-verify").payload["entered"] is True
    ctx.runtime.reflect(criteria(("a", "b", "d")), op_id="op-reflect")
    refused = ctx.runtime.complete(op_id="op-complete")
    assert refused.payload["completed"] is False
    assert "failed or are blocked" in refused.payload["reason"]
    assert ctx.state.status is CycleStatus.REFLECTING
    audit(ctx)


def test_checkpoint_persistence_crash_requires_reconciliation_without_rerun(tmp_path):
    ctx, tasks = three_wave_context(tmp_path)
    worker = DeterministicWorker(failures=("c",))
    run_wave(ctx, worker, "wave1")
    ctx.runtime.dispatch_wave(op_prefix="wave2-dispatch")
    ctx.runtime.start_wave(op_prefix="wave2-start")
    ctx.runtime.ingest_result(worker.run(ctx, "c"), op_id="wave2-ingest-c")

    result_d = worker.run(ctx, "d")
    calls_before = list(worker.calls)
    original_save = ctx.store.save_runtime_checkpoint
    ctx.store.save_runtime_checkpoint = lambda *_a, **_k: (_ for _ in ()).throw(
        RuntimeError("simulated checkpoint persistence failure"))
    with pytest.raises(RuntimeTransactionError):
        ctx.runtime.ingest_result(result_d, op_id="wave2-ingest-d")
    ctx.store.save_runtime_checkpoint = original_save

    recovered = ctx.runtime.recover()
    assert recovered.restored is True
    assert recovered.needs_reconciliation is True
    assert "wave2-ingest-d" in recovered.incomplete_operations
    assert "wave2-ingest-d" not in recovered.committed_operations
    restored = recovered.restored_scheduler.snapshot()
    assert restored["c"]["status"] == "FAILED"
    assert restored["d"]["status"] == "RUNNING"  # durable checkpoint predates the effect
    assert restored["e"]["status"] == "BLOCKED"
    assert worker.calls == calls_before
