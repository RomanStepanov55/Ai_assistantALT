"""Deterministic model-based sequences over the runtime state machine.

``hypothesis`` is not installed, so this module implements a small seeded
generator. A sequence is a list of action names; replay is deterministic because
each action resolves its own identifiers from the current owners. If an
invariant ever breaks, the failing action list is shrunk to the shortest failing
prefix and written to the test directory instead of being lost.
"""
import json
import random

import pytest

from brain.contracts import CycleStatus
from brain.runtime_invariants import check_invariants
from brain.task_orchestrator import TaskSpec

from runtime_harness import (build_runtime, criteria, evidence_record, success_result)

LEGAL_TRANSITIONS = {
    CycleStatus.CREATED: "understand",
    CycleStatus.UNDERSTANDING: "reason",
    CycleStatus.REASONING: "plan",
}


class SequenceFailure(AssertionError):
    def __init__(self, seed, actions, cause):
        self.seed = seed
        self.actions = tuple(actions)
        self.cause = cause
        super().__init__(f"seed={seed} actions={tuple(actions)} cause={cause!r}")


class Model:
    def __init__(self, tmp_path):
        self.ctx = build_runtime(tmp_path)
        self.ctx.runtime.initialize()
        self.log = []

    @property
    def status(self):
        return self.ctx.state.status

    def payload(self):
        return self.ctx.state.snapshot().checkpoint.state

    def audit(self):
        report = check_invariants(state=self.ctx.state, scheduler=self.ctx.scheduler,
                                  budget=self.ctx.budget, evidence=self.ctx.evidence,
                                  store=self.ctx.store)
        if not report.consistent:
            raise AssertionError(f"invariant drift: {report.issues}")

    def candidates(self):
        status = self.status
        if status is CycleStatus.COMPLETED:
            return []
        if status in LEGAL_TRANSITIONS:
            return [LEGAL_TRANSITIONS[status]]
        if status is CycleStatus.PLANNING:
            return ["register"] if not self.payload().get("task_specs") else ["delegate"]
        if status is CycleStatus.DELEGATING:
            actions = ["dispatch"] if not self.payload().get("dispatch_assignments") else ["start"]
            return actions + ["illegal_dispatch"]
        if status is CycleStatus.EXECUTING:
            started = self.payload().get("execution_started_assignment_ids", [])
            receipts = self.payload().get("agent_results", [])
            if started and not receipts:
                return ["ingest", "illegal_verify"]
            if receipts:
                return ["verify"]
            return ["illegal_start"]
        if status is CycleStatus.VERIFYING:
            return ["reflect", "illegal_complete"]
        if status is CycleStatus.REFLECTING:
            return ["complete", "illegal_verify"]
        return []

    def act(self, name):
        runtime = self.ctx.runtime
        status = self.status
        if name in {"understand", "reason", "plan"}:
            target = {"understand": CycleStatus.UNDERSTANDING,
                      "reason": CycleStatus.REASONING,
                      "plan": CycleStatus.PLANNING}[name]
            runtime.transition(target, op_id=f"op-{name}-{len(self.log)}")
        elif name == "register":
            runtime.register_tasks(
                [TaskSpec("task-1", "collect facts", required_capabilities=("research",))],
                op_id=f"op-register-{len(self.log)}")
        elif name == "delegate":
            runtime.transition(CycleStatus.DELEGATING, op_id=f"op-delegate-{len(self.log)}")
        elif name == "dispatch":
            runtime.dispatch_task("task-1", op_id=f"op-dispatch-{len(self.log)}")
        elif name == "start":
            assignment = self.payload()["dispatch_assignments"][0]["assignment_id"]
            runtime.start_assignment(assignment, op_id=f"op-start-{len(self.log)}")
        elif name == "ingest":
            if self.ctx.evidence.get("ev-1") is None:
                evidence_record(self.ctx.evidence)
            runtime.ingest_result(success_result(), op_id=f"op-ingest-{len(self.log)}")
        elif name == "verify":
            runtime.verify(op_id=f"op-verify-{len(self.log)}")
        elif name == "reflect":
            runtime.reflect(criteria(), op_id=f"op-reflect-{len(self.log)}")
        elif name == "complete":
            runtime.complete(op_id=f"op-complete-{len(self.log)}")
        elif name == "illegal_dispatch":
            with pytest.raises(Exception):
                runtime.dispatch_task("task-does-not-exist", op_id=f"op-bad-dispatch-{len(self.log)}")
        elif name == "illegal_start":
            with pytest.raises(Exception):
                runtime.start_assignment("assignment-does-not-exist",
                                         op_id=f"op-bad-start-{len(self.log)}")
        elif name == "illegal_verify":
            with pytest.raises(RuntimeError):
                runtime.transition(CycleStatus.VERIFYING, op_id=f"op-bad-verify-{len(self.log)}")
        elif name == "illegal_complete":
            with pytest.raises(RuntimeError):
                runtime.transition(CycleStatus.COMPLETED, op_id=f"op-bad-complete-{len(self.log)}")
        else:
            raise AssertionError(f"unknown action {name}")
        self.log.append(name)
        self.audit()


def replay(tmp_path, actions):
    model = Model(tmp_path)
    for index, name in enumerate(actions):
        model.act(name)
    return model


def generate(seed, rng, *, max_actions=40):
    """Return a deterministic action list by simulating the same choices."""
    actions = []
    # The generator mirrors the model's status transitions without touching a
    # database; only the branch structure is shared by construction.
    status = CycleStatus.CREATED
    registered = dispatched = ingested = False
    for _ in range(max_actions):
        if status is CycleStatus.COMPLETED:
            break
        if status in LEGAL_TRANSITIONS:
            name = LEGAL_TRANSITIONS[status]
        elif status is CycleStatus.PLANNING:
            name = "register" if not registered else "delegate"
        elif status is CycleStatus.DELEGATING:
            name = "dispatch" if not dispatched else "start"
        elif status is CycleStatus.EXECUTING:
            name = "ingest" if not ingested else "verify"
        elif status is CycleStatus.VERIFYING:
            name = "reflect"
        elif status is CycleStatus.REFLECTING:
            name = "complete"
        else:
            break
        actions.append(name)
        # Optional illegal probe before the legal action takes effect.
        if rng.random() < 0.2:
            probe = {"DELEGATING": "illegal_dispatch", "EXECUTING": "illegal_verify",
                     "VERIFYING": "illegal_complete", "REFLECTING": "illegal_verify"}.get(status.value)
            if probe:
                actions.append(probe)
        if name == "understand":
            status = CycleStatus.UNDERSTANDING
        elif name == "reason":
            status = CycleStatus.REASONING
        elif name == "plan":
            status = CycleStatus.PLANNING
        elif name == "register":
            registered = True
        elif name == "delegate":
            status = CycleStatus.DELEGATING
        elif name == "dispatch":
            dispatched = True
        elif name == "start":
            status = CycleStatus.EXECUTING
        elif name == "ingest":
            ingested = True
        elif name == "verify":
            status = CycleStatus.VERIFYING
        elif name == "reflect":
            status = CycleStatus.REFLECTING
        elif name == "complete":
            status = CycleStatus.COMPLETED
    return actions


def shrink(tmp_path, actions, predicate):
    """Return the shortest failing prefix accepted by ``predicate``."""
    for length in range(1, len(actions) + 1):
        prefix = actions[:length]
        if predicate(prefix):
            return prefix
    return list(actions)


@pytest.mark.parametrize("seed", range(20))
def test_seeded_sequences_reach_completion_without_drift(tmp_path, seed):
    rng = random.Random(seed)
    actions = generate(seed, rng)
    try:
        model = replay(tmp_path, actions)
    except Exception as exc:  # pragma: no cover - retained for real failures
        counter = {"n": 0}

        def fails(prefix):
            counter["n"] += 1
            scratch = tmp_path / f"shrink-{counter['n']}"
            scratch.mkdir()
            try:
                replay(scratch, prefix)
            except Exception:
                return True
            return False

        minimal = shrink(tmp_path, actions, fails)
        (tmp_path / f"failure-seed-{seed}.json").write_text(
            json.dumps({"seed": seed, "actions": minimal}, indent=2))
        raise SequenceFailure(seed, minimal, exc) from exc
    assert model.status is CycleStatus.COMPLETED
    assert model.payload()["verification_summary"]["verification_complete"] is True
    assert set(model.log) >= {"understand", "reason", "plan", "register", "delegate",
                              "dispatch", "start", "ingest", "verify", "reflect", "complete"}
