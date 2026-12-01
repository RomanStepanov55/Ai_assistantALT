"""Multi-wave DAG execution over the composed cycle runtime.

A later wave is reserved while the cycle is already EXECUTING, and only for a
task whose dependencies have succeeded. Every scenario is local and injected:
there is no model call, no external process and no agent code.
"""
import pytest

from brain.budget_manager import BudgetLimits
from brain.contracts import AgentResult, CycleStatus
from brain.runtime_invariants import check_invariants
from brain.task_orchestrator import (AgentScheduler, SchedulerError, TaskSpec,
                                     TaskStatus)

from runtime_harness import (build_runtime, criteria, evidence_record,
                             success_result, to_delegating)


def audit(ctx):
    report = check_invariants(state=ctx.state, scheduler=ctx.scheduler,
                              budget=ctx.budget, evidence=ctx.evidence,
                              store=ctx.store)
    assert report.consistent, report.issues
    return report


def dag_tasks():
    return [
        TaskSpec("a", "gather alpha", required_capabilities=("research",), priority=2),
        TaskSpec("b", "gather beta", required_capabilities=("research",), priority=1),
        TaskSpec("c", "merge alpha", dependencies=("a",),
                 required_capabilities=("research",)),
        TaskSpec("d", "merge beta", dependencies=("b",),
                 required_capabilities=("research",)),
        TaskSpec("e", "combine both", dependencies=("c", "d"),
                 required_capabilities=("research",)),
    ]


def dag_context(tmp_path, *, max_parallel=2, limits=None, tasks=None):
    ctx = build_runtime(tmp_path, max_parallel=max_parallel, limits=limits)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime, tasks or dag_tasks())
    return ctx


def failed_result(task_id, refs=("ev-1",)):
    return AgentResult(agent_id="agent-a", task_id=task_id, status="failed",
                       claims=[], evidence_refs=list(refs),
                       errors=["simulated worker failure"])


def ingest(ctx, task_id, op_id):
    return ctx.runtime.ingest_result(success_result(task_id), op_id=op_id)


def dispatchable(ctx):
    return ctx.runtime.next_wave()


def test_dependency_waves_are_layered_and_deterministic():
    scheduler = AgentScheduler(max_parallel=3)
    scheduler.add_tasks(dag_tasks())
    assert scheduler.dependency_waves() == (("a", "b"), ("c", "d"), ("e",))
    assert [task.task_id for task in scheduler.dependency_ready()] == ["a", "b"]
    scheduler.cancel("a")
    # A cancelled root blocks only its own descendants; the independent root
    # stays ready and is selected deterministically.
    assert [task.task_id for task in scheduler.dependency_ready()] == ["b"]
    assert scheduler.status("c") is TaskStatus.BLOCKED
    assert scheduler.status("e") is TaskStatus.BLOCKED


def test_three_wave_dag_runs_one_wave_at_a_time(tmp_path):
    ctx = dag_context(tmp_path)
    evidence_record(ctx.evidence)

    first = ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    assert [task_id for task_id, _ in first.dispatched] == ["a", "b"]
    assert first.wave.wave_index == 1
    assert ctx.state.status is CycleStatus.DELEGATING
    audit(ctx)

    started = ctx.runtime.start_wave()
    assert [task_id for task_id, _ in started.started] == ["a", "b"]
    assert ctx.state.status is CycleStatus.EXECUTING
    assert ctx.runtime.next_wave().dispatchable is False
    audit(ctx)

    ingest(ctx, "a", "op-ingest-a")
    # One independent root is still running: the conservative wave barrier
    # keeps the next wave closed even though C's own dependency is satisfied.
    assert ctx.runtime.next_wave().dispatchable is False
    assert ctx.runtime.next_wave().active_task_ids == ("b",)
    audit(ctx)

    ingest(ctx, "b", "op-ingest-b")
    wave2 = ctx.runtime.next_wave()
    assert wave2.dispatchable is True and wave2.ready_task_ids == ("c", "d")
    assert wave2.wave_index == 2
    second = ctx.runtime.dispatch_wave(op_prefix="op-wave2")
    assert [task_id for task_id, _ in second.dispatched] == ["c", "d"]
    assert ctx.state.status is CycleStatus.EXECUTING
    ctx.runtime.start_wave(op_prefix="op-start-wave2")
    ingest(ctx, "c", "op-ingest-c")
    ingest(ctx, "d", "op-ingest-d")
    audit(ctx)

    wave3 = ctx.runtime.next_wave()
    assert wave3.ready_task_ids == ("e",) and wave3.wave_index == 3
    third = ctx.runtime.dispatch_wave(op_prefix="op-wave3")
    assert [task_id for task_id, _ in third.dispatched] == ["e"]
    ctx.runtime.start_wave(op_prefix="op-start-wave3")
    ingest(ctx, "e", "op-ingest-e")
    audit(ctx)

    assert ctx.runtime.next_wave().dispatchable is False
    assert ctx.runtime.next_wave().ready_task_ids == ()
    assert ctx.runtime.verify(op_id="op-verify").payload["entered"] is True
    assert ctx.runtime.reflect(criteria(("a", "b", "c", "d", "e")),
                               op_id="op-reflect").payload["verification_complete"] is True
    assert ctx.runtime.complete(op_id="op-complete").payload["completed"] is True
    assert ctx.state.status is CycleStatus.COMPLETED
    audit(ctx)

    records = ctx.state.snapshot().checkpoint.state["dispatch_assignments"]
    assert [record["task_id"] for record in records] == ["a", "b", "c", "d", "e"]
    assert all(record["status"] == "SUCCEEDED" for record in records)


def test_direct_dispatch_of_a_ready_later_wave_is_allowed_while_executing(tmp_path):
    ctx = dag_context(tmp_path)
    evidence_record(ctx.evidence)
    ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    ctx.runtime.start_wave()
    ingest(ctx, "a", "op-ingest-a")

    # The low-level single-task operation allows any dependency-ready task
    # inside slot limits; only the batch planner enforces the in-flight barrier.
    report = ctx.runtime.dispatch_task("c", op_id="op-dispatch-c")
    assert report.payload["task_id"] == "c"
    assert ctx.state.status is CycleStatus.EXECUTING
    assert ctx.scheduler.status("c") is TaskStatus.ASSIGNED
    audit(ctx)


def test_failure_propagation_blocks_dependents_and_completion(tmp_path):
    ctx = dag_context(tmp_path)
    evidence_record(ctx.evidence)
    ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    ctx.runtime.start_wave()

    failed = ctx.runtime.ingest_result(failed_result("a"), op_id="op-ingest-a")
    assert failed.payload["accepted"] is True
    ingest(ctx, "b", "op-ingest-b")
    assert ctx.scheduler.status("a") is TaskStatus.FAILED
    assert ctx.scheduler.status("c") is TaskStatus.BLOCKED
    assert ctx.scheduler.status("e") is TaskStatus.BLOCKED
    audit(ctx)

    wave2 = ctx.runtime.next_wave()
    assert wave2.ready_task_ids == ("d",)
    assert wave2.blocked_task_ids == ("c", "e")
    ctx.runtime.dispatch_wave(op_prefix="op-wave2")
    ctx.runtime.start_wave(op_prefix="op-start-wave2")
    ingest(ctx, "d", "op-ingest-d")
    audit(ctx)

    after = ctx.runtime.next_wave()
    assert after.dispatchable is False
    assert "failure propagation" in after.reason
    records = ctx.state.snapshot().checkpoint.state["dispatch_assignments"]
    assert [record["task_id"] for record in records] == ["a", "b", "d"]

    assert ctx.runtime.verify(op_id="op-verify").payload["entered"] is True
    reflected = ctx.runtime.reflect(criteria(("b", "d")), op_id="op-reflect")
    assert reflected.payload["verification_complete"] is True
    refused = ctx.runtime.complete(op_id="op-complete")
    assert refused.payload["completed"] is False
    assert "failed or are blocked" in refused.payload["reason"]
    assert ctx.state.status is CycleStatus.REFLECTING
    audit(ctx)


def test_cancelling_an_independent_task_leaves_completion_eligible(tmp_path):
    tasks = [
        TaskSpec("a", "optional branch", required_capabilities=("research",)),
        TaskSpec("b", "delivered branch", required_capabilities=("research",)),
    ]
    ctx = dag_context(tmp_path, tasks=tasks)
    evidence_record(ctx.evidence)
    # Cancellation of a queued task is an explicit operator decision, not a
    # failure: it blocks its own dependents (none here) and nothing else.
    ctx.runtime.cancel_task("a", op_id="op-cancel-a", reason="branch dropped")
    assert ctx.scheduler.status("a") is TaskStatus.CANCELLED
    wave = ctx.runtime.next_wave()
    assert wave.ready_task_ids == ("b",)
    ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    ctx.runtime.start_wave()
    ingest(ctx, "b", "op-ingest-b")
    assert ctx.runtime.verify(op_id="op-verify").payload["entered"] is True
    assert ctx.runtime.reflect(criteria(("b",)),
                               op_id="op-reflect").payload["verification_complete"] is True
    assert ctx.runtime.complete(op_id="op-complete").payload["completed"] is True
    assert ctx.state.status is CycleStatus.COMPLETED
    audit(ctx)


def test_cancelling_an_untouched_reservation_refunds_and_blocks_dependents(tmp_path):
    limits = BudgetLimits(max_steps=10, max_calls=10, max_tokens=1000)
    ctx = dag_context(tmp_path, limits=limits)
    evidence_record(ctx.evidence)
    ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    used_steps, used_calls = ctx.budget.usage.steps, ctx.budget.usage.calls
    assert (used_steps, used_calls) == (2, 2)

    report = ctx.runtime.cancel_task("a", op_id="op-cancel-a", reason="operator stop")
    assert report.payload["was_assigned"] is True
    assert (ctx.budget.usage.steps, ctx.budget.usage.calls) == (1, 1)
    assert ctx.scheduler.status("a") is TaskStatus.CANCELLED
    assert ctx.scheduler.status("c") is TaskStatus.BLOCKED
    record = next(item for item in
                  ctx.state.snapshot().checkpoint.state["dispatch_assignments"]
                  if item["task_id"] == "a")
    assert record["status"] == "CANCELLED"
    audit(ctx)

    started = ctx.runtime.start_wave()
    assert [task_id for task_id, _ in started.started] == ["b"]
    ingest(ctx, "b", "op-ingest-b")
    wave2 = ctx.runtime.next_wave()
    assert wave2.ready_task_ids == ("d",)
    assert wave2.blocked_task_ids == ("c", "e")
    audit(ctx)


def test_a_started_task_cannot_be_cancelled(tmp_path):
    ctx = dag_context(tmp_path)
    first = ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    assignment = dict(first.dispatched)["a"]
    ctx.runtime.start_assignment(assignment, op_id="op-start-a")
    before = ctx.state.snapshot()
    with pytest.raises(SchedulerError):
        ctx.runtime.cancel_task("a", op_id="op-cancel-a")
    assert ctx.state.snapshot().checkpoint.to_dict() == before.checkpoint.to_dict()
    assert ctx.scheduler.status("a") is TaskStatus.RUNNING
    assert ctx.store.get_operation("op-cancel-a")["state"] == "ABORTED"
    audit(ctx)


def test_a_never_terminal_dependency_keeps_later_waves_closed(tmp_path):
    ctx = dag_context(tmp_path)
    evidence_record(ctx.evidence)
    ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    ctx.runtime.start_wave()

    assert ctx.runtime.next_wave().dispatchable is False
    with pytest.raises(RuntimeError):
        ctx.runtime.dispatch_task("c", op_id="op-dispatch-c-early")
    refused = ctx.runtime.verify(op_id="op-verify")
    assert refused.payload["entered"] is False
    assert ctx.state.status is CycleStatus.EXECUTING
    assert ctx.scheduler.status("c") is TaskStatus.QUEUED
    audit(ctx)


def test_multiple_ready_tasks_are_ordered_by_priority_then_id(tmp_path):
    tasks = [
        TaskSpec("alpha", "low", required_capabilities=("research",), priority=0),
        TaskSpec("beta", "high", required_capabilities=("research",), priority=5),
        TaskSpec("gamma", "high", required_capabilities=("research",), priority=5),
    ]
    ctx = dag_context(tmp_path, max_parallel=3, tasks=tasks)
    wave = ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    assert [task_id for task_id, _ in wave.dispatched] == ["beta", "gamma", "alpha"]
    assignments = dict(wave.dispatched)
    assert assignments["beta"] == "assignment-1"
    assert assignments["gamma"] == "assignment-2"
    assert assignments["alpha"] == "assignment-3"
    audit(ctx)


def test_budget_is_enforced_across_waves(tmp_path):
    limits = BudgetLimits(max_steps=2, max_calls=2, max_tokens=1000)
    tasks = [
        TaskSpec("alpha", "first", required_capabilities=("research",)),
        TaskSpec("beta", "second", required_capabilities=("research",)),
        TaskSpec("gamma", "third", required_capabilities=("research",)),
        TaskSpec("delta", "downstream", dependencies=("alpha",),
                 required_capabilities=("research",)),
    ]
    ctx = dag_context(tmp_path, max_parallel=3, limits=limits, tasks=tasks)
    evidence_record(ctx.evidence)
    wave = ctx.runtime.dispatch_wave(op_prefix="op-wave1")
    assert [task_id for task_id, _ in wave.dispatched] == ["alpha", "beta"]
    assert wave.failed and wave.failed[0][0] == "gamma"
    assert "BudgetExceeded" in wave.failed[0][1]
    assert (ctx.budget.usage.steps, ctx.budget.usage.calls) == (2, 2)
    assert ctx.scheduler.status("gamma") is TaskStatus.QUEUED
    audit(ctx)

    ctx.runtime.start_wave()
    ingest(ctx, "alpha", "op-ingest-alpha")
    ingest(ctx, "beta", "op-ingest-beta")
    later = ctx.runtime.dispatch_wave(op_prefix="op-wave2")
    assert later.dispatched == () and later.failed and later.failed[0][0] == "delta"
    assert (ctx.budget.usage.steps, ctx.budget.usage.calls) == (2, 2)
    assert ctx.scheduler.status("delta") is TaskStatus.QUEUED
    assert ctx.scheduler.status("gamma") is TaskStatus.QUEUED
    audit(ctx)


def test_registration_rejects_missing_cycle_and_duplicate_dependencies(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    from runtime_harness import to_planning
    to_planning(ctx.runtime)

    with pytest.raises(SchedulerError):
        ctx.runtime.register_tasks(
            [TaskSpec("x", "missing", dependencies=("ghost",))], op_id="op-missing")
    assert ctx.scheduler.snapshot() == {}
    assert "task_specs" not in ctx.state.snapshot().checkpoint.state
    assert ctx.store.get_operation("op-missing")["state"] == "ABORTED"

    with pytest.raises(SchedulerError):
        ctx.runtime.register_tasks(
            [TaskSpec("p", "p", dependencies=("q",)),
             TaskSpec("q", "q", dependencies=("p",))], op_id="op-cycle")
    assert ctx.scheduler.snapshot() == {}
    assert "task_specs" not in ctx.state.snapshot().checkpoint.state

    with pytest.raises(ValueError):
        TaskSpec("z", "z", dependencies=("y", "y"))
