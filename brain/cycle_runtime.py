"""Transactional composition runtime for ACA 2.0 cycles.

``CycleRuntime`` is the only component that couples the mutable owners (cycle
state, scheduler, budget counters, evidence) to the durable operation journal.
It does not own those stores; it enforces one protocol around each mutation:

    prepare (durable intent) -> mutation -> apply -> durable snapshot -> commit

Only a COMMITTED operation is evidence that a mutation is both accepted by every
owner and durable. PREPARED and APPLIED operations are reported by
:meth:`CycleRuntime.recover` as incomplete and block automatic replay. External
work is never re-executed by recovery: it reconstructs local bookkeeping only.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from .agent_protocol import AgentRegistry
from .budget_manager import BudgetManager
from .cognitive_state_manager import CognitiveStateManager
from .contracts import (AgentResult, CycleCheckpoint, CycleStatus, EvidenceRecord,
                        EvidenceStatus)
from .coordinator_registry import CoordinatorRegistry
from .cycle_dispatch import DispatchCompensationError, dispatch_into_cycle
from .cycle_journal_bridge import CycleJournalBridge
from .cycle_waves import WaveReport, plan_next_wave
from .evidence_store import EvidenceStore
from .journal_integrity import verify_operation_journal
from .reflection_entry import enter_reflection
from .completion_entry import complete_cycle
from .evidence_validator import EvidenceValidator
from .local_event_store import LocalEventStore
from . import recovery_protocol
from .result_ingestion import ingest_agent_result
from .runtime_events import ENVELOPE_EVENTS
from .runtime_invariants import check_invariants
from .runtime_reconciliation import (ReconciliationReport, _check_budget,
                                     evidence_health,
                                     reconcile as reconcile_checkpoint)
from .task_orchestrator import AgentScheduler, TaskSpec, TaskStatus
from .verification_entry import enter_verification


class RuntimeTransactionError(RuntimeError):
    """A mutation could not be brought to a committed, durable state."""


class PartialEffectError(RuntimeTransactionError):
    """A mutation changed an owner before failing; it must not be aborted."""


@dataclass(frozen=True)
class RuntimeReport:
    op_id: str
    kind: str
    replayed: bool
    revision: int
    payload: dict


@dataclass(frozen=True)
class WaveDispatchReport:
    """Outcome of reserving one wave; every reservation is its own operation."""

    dispatched: tuple
    failed: tuple
    wave: WaveReport

    @property
    def complete(self) -> bool:
        return bool(self.dispatched) and not self.failed


@dataclass(frozen=True)
class WaveStartReport:
    """Outcome of starting every reserved assignment in a deterministic order."""

    started: tuple
    failed: tuple

    @property
    def complete(self) -> bool:
        return bool(self.started) and not self.failed


@dataclass(frozen=True)
class RuntimeRecoveryReport:
    restored: bool
    cycle_id: str
    status: Optional[CycleStatus]
    revision: Optional[int]
    checkpoint_journal_seq: Optional[int]
    restored_state: Optional[CognitiveStateManager]
    restored_evidence: Optional[EvidenceStore]
    restored_budget: Optional[BudgetManager]
    committed_operations: tuple
    aborted_operations: tuple
    incomplete_operations: tuple
    needs_reconciliation: bool
    reasons: tuple
    restored_scheduler: Optional[AgentScheduler] = None
    checkpoint_generation: Optional[int] = None
    protocol: tuple = ()
    classification: str = recovery_protocol.RECOVERY_REFUSED
    evidence_findings: tuple = ()


def _task_specs_from_state(state: CognitiveStateManager) -> tuple:
    payload = state.snapshot().checkpoint.state
    records = payload.get("task_specs", [])
    if not isinstance(records, list):
        raise RuntimeTransactionError("task_specs state is malformed")
    specs = []
    for record in records:
        if not isinstance(record, dict):
            raise RuntimeTransactionError("task specification is not a dict")
        try:
            specs.append(TaskSpec(
                task_id=record["task_id"],
                description=record["description"],
                dependencies=tuple(record.get("dependencies", ())),
                required_capabilities=tuple(record.get("required_capabilities", ())),
                priority=record.get("priority", 0),
            ))
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeTransactionError(f"task specification is invalid: {type(exc).__name__}") from exc
    return tuple(specs)


def _result_request(result: AgentResult) -> dict:
    return {
        "task_id": result.task_id, "agent_id": result.agent_id, "status": result.status,
        "claims": [{"text": c.text, "evidence_refs": list(c.evidence_refs),
                   "confidence": c.confidence} for c in result.claims],
        "evidence_refs": list(result.evidence_refs),
        "assumptions": list(result.assumptions),
        "uncertainties": list(result.uncertainties),
        "errors": list(result.errors),
        "confidence": result.confidence,
    }


class CycleRuntime:
    """Enforces the operation protocol across the cycle owners it is given."""

    def __init__(self, state: CognitiveStateManager, scheduler: AgentScheduler,
                 store: LocalEventStore, *, journal: Optional[CycleJournalBridge] = None,
                 budget: Optional[BudgetManager] = None,
                 evidence: Optional[EvidenceStore] = None,
                 validator: Optional[EvidenceValidator] = None,
                 agents: Optional[AgentRegistry] = None,
                 coordinators: Optional[CoordinatorRegistry] = None):
        if not isinstance(state, CognitiveStateManager):
            raise TypeError("state must be CognitiveStateManager")
        if not isinstance(scheduler, AgentScheduler):
            raise TypeError("scheduler must be AgentScheduler")
        if not isinstance(store, LocalEventStore):
            raise TypeError("store must be LocalEventStore")
        if journal is not None and not isinstance(journal, CycleJournalBridge):
            raise TypeError("journal must be CycleJournalBridge or None")
        if budget is not None and not isinstance(budget, BudgetManager):
            raise TypeError("budget must be BudgetManager or None")
        if evidence is not None and not isinstance(evidence, EvidenceStore):
            raise TypeError("evidence must be EvidenceStore or None")
        if validator is not None and not isinstance(validator, EvidenceValidator):
            raise TypeError("validator must be EvidenceValidator or None")
        if agents is not None and not isinstance(agents, AgentRegistry):
            raise TypeError("agents must be AgentRegistry or None")
        if coordinators is not None and not isinstance(coordinators, CoordinatorRegistry):
            raise TypeError("coordinators must be CoordinatorRegistry or None")
        self.state = state
        self.scheduler = scheduler
        self.store = store
        self.journal = journal if journal is not None else CycleJournalBridge(store)
        self.budget = budget
        self.evidence = evidence
        self.validator = validator
        self.agents = agents
        self.coordinators = coordinators
        # Durable checkpoint generation this instance is based on. ``None``
        # means "this instance has neither written nor recovered a checkpoint";
        # writing then requires that no durable checkpoint already exists.
        self._generation: Optional[int] = None
        if budget is not None:
            # Budget must be enforced at the scheduler boundary. A runtime-level
            # counter that the scheduler never debits is a bypass, not a guard.
            if scheduler.budget is None:
                scheduler.budget = budget
            elif scheduler.budget is not budget:
                raise ValueError("runtime and scheduler must share one BudgetManager")

    @property
    def cycle_id(self) -> str:
        return self.state.snapshot().checkpoint.cycle_id

    # ------------------------------------------------------------------
    # Protocol core
    # ------------------------------------------------------------------

    def _abort(self, op_id: str, exc: Exception, *, phase: str) -> None:
        reason = f"{phase}: {type(exc).__name__}: {exc}"
        try:
            self.store.abort_operation(op_id, reason)
        except Exception:
            # Never mask the original failure; the missing abort marker makes
            # the operation PREPARED, which recovery already reports.
            pass

    def _persist_snapshot(self, *, expected_generation: Optional[int]) -> None:
        snap = self.state.snapshot()
        extras = {}
        if self.evidence is not None:
            extras["evidence"] = self.evidence.snapshot()
        if self.budget is not None:
            extras["budget"] = self.budget.snapshot()
        extras["scheduler"] = {"max_parallel": self.scheduler.max_parallel}
        # One transaction writes the journal markers, the legacy anchor, the
        # evidence rows and the runtime checkpoint. Splitting these writes used
        # to leave a window where the checkpoint described evidence the store
        # never received (or the reverse).
        record = self.store.save_runtime_checkpoint(
            self.cycle_id,
            checkpoint=snap.checkpoint.to_dict(),
            revision=snap.revision,
            extras=extras,
            evidence=self.evidence.snapshot() if self.evidence is not None else None,
            expected_generation=expected_generation,
            expect_absent=expected_generation is None,
        )
        self._generation = record["generation"]

    def _require_write_authority(self) -> None:
        """Refuse to write a cycle whose durable checkpoint this instance never read.

        Without this, a freshly constructed runtime could overwrite a newer
        durable checkpoint with its own in-memory view. Callers resume by
        calling :meth:`recover` first, which learns the durable generation.
        """
        if self._generation is not None:
            return
        if self.store.checkpoint_generation(self.cycle_id) is not None:
            raise RuntimeTransactionError(
                "a durable checkpoint exists for this cycle; call recover() before mutating")

    def _run(self, op_id: str, kind: str, request: dict, mutate, *,
             commit_if=None) -> RuntimeReport:
        if not isinstance(op_id, str) or not op_id.strip():
            raise ValueError("op_id must be a non-empty string")
        self._require_write_authority()
        expected_generation = self._generation
        prepared = self.store.prepare_operation(self.cycle_id, op_id, kind, request)
        if prepared["state"] == "COMMITTED":
            payload = prepared["result"]
            if not isinstance(payload, dict):
                raise RuntimeTransactionError(f"committed operation {op_id} has no result")
            return RuntimeReport(op_id, kind, True,
                                 int(payload.get("revision", self.state.revision)), payload)
        if prepared["state"] == "APPLIED":
            raise RuntimeTransactionError(
                f"operation {op_id} was applied but not committed; recover and reconcile before retry")
        if prepared["reused"]:
            # A PREPARED record means an earlier attempt stopped before commit;
            # re-running the mutation could duplicate an unknown effect.
            raise RuntimeTransactionError(
                f"operation {op_id} was prepared by an earlier attempt; reconcile before retry")
        try:
            payload = mutate()
        except PartialEffectError as exc:
            # Some owner already changed. Record what we know and leave the
            # operation APPLIED so recovery requires explicit reconciliation.
            try:
                self.store.apply_operation(op_id, {
                    "revision": self.state.revision,
                    "needs_reconciliation": True,
                    "error": f"{type(exc).__name__}: {exc}",
                })
            except Exception:
                pass
            raise RuntimeTransactionError(
                f"operation {op_id} partially mutated owners; reconciliation required") from exc
        except Exception as exc:
            self._abort(op_id, exc, phase="mutation")
            raise
        if not isinstance(payload, dict):
            self._abort(op_id, TypeError("mutate must return a dict"), phase="mutation")
            raise RuntimeTransactionError(f"operation {op_id} returned no payload")
        payload = dict(payload)
        payload.setdefault("revision", self.state.revision)
        try:
            self.store.apply_operation(op_id, payload)
            self._persist_snapshot(expected_generation=expected_generation)
        except Exception as exc:
            # Deliberately do not abort: the owners were mutated and the durable
            # snapshot is unconfirmed, which is exactly an APPLIED/incomplete
            # operation that recovery must surface for reconciliation.
            raise RuntimeTransactionError(
                f"operation {op_id} mutated live state but durable persistence failed; "
                "reconciliation required") from exc
        if commit_if is not None and not commit_if(payload):
            raise RuntimeTransactionError(
                f"operation {op_id} applied but is not safe to commit; reconciliation required")
        try:
            self.store.commit_operation(op_id, payload)
        except Exception as exc:
            # The effect and its durable snapshot exist; only the commit marker
            # is missing, which recovery may finalize as pure bookkeeping.
            raise RuntimeTransactionError(
                f"operation {op_id} applied but its commit marker could not be written; "
                "reconciliation may finalize it") from exc
        return RuntimeReport(op_id, kind, False, int(payload["revision"]), payload)

    # ------------------------------------------------------------------
    # Lifecycle and task operations
    # ------------------------------------------------------------------

    def initialize(self, *, op_id: str = "initialize") -> RuntimeReport:
        request = {"cycle_id": self.cycle_id, "goal": self.state.snapshot().checkpoint.goal}
        return self._run(op_id, "initialize_cycle", request,
                         lambda: {"revision": self.state.revision,
                                  "status": self.state.status.value})

    def transition(self, target: CycleStatus, *, op_id: str, reason: str = "",
                   success_criteria_met: bool = False,
                   verification_passed: bool = False) -> RuntimeReport:
        target = target if isinstance(target, CycleStatus) else CycleStatus(target)
        # Verified completion and reflection have dedicated gates; a raw
        # transition must not be able to bypass the recorded verification
        # summary that `complete()` checks.
        if target is CycleStatus.COMPLETED:
            raise RuntimeError("COMPLETED requires complete(); a raw transition may not bypass verification")
        if target is CycleStatus.REFLECTING:
            raise RuntimeError("REFLECTING requires reflect(); a raw transition may not skip criteria evaluation")
        if target is CycleStatus.VERIFYING:
            raise RuntimeError("VERIFYING requires verify(); a raw transition may not skip the execution barrier")
        request = {"target": target.value, "reason": reason,
                   "success_criteria_met": success_criteria_met,
                   "verification_passed": verification_passed}

        def mutate():
            snap = self.state.snapshot()
            self.state.transition(target, reason=reason,
                                  success_criteria_met=success_criteria_met,
                                  verification_passed=verification_passed,
                                  expected_revision=snap.revision)
            # Journal only after the guard accepted the transition: an intent
            # must never survive as a fact the state did not reach.
            try:
                self.journal.transition(self.state, target, reason=reason,
                                        success_criteria_met=success_criteria_met,
                                        verification_passed=verification_passed)
            except Exception as exc:
                # The state already moved; an ABORTED record would hide that.
                raise PartialEffectError(
                    "cycle state transitioned but its journal entry failed") from exc
            return {"status": self.state.status.value,
                    "previous": snap.checkpoint.status.value,
                    "revision": self.state.revision}

        return self._run(op_id, "lifecycle_transition", request, mutate)

    def verify(self, *, op_id: str, reason: str = "") -> RuntimeReport:
        """Enter VERIFYING only through the scheduler execution barrier."""
        request = {"reason": reason}

        def mutate():
            report = enter_verification(self.state, self.scheduler)
            return {
                "entered": report.entered,
                "status": self.state.status.value,
                "reason": report.reason,
                "unfinished": list(report.barrier.unfinished),
                "failed": list(report.barrier.failed),
                "revision": self.state.revision,
            }

        return self._run(op_id, "enter_verification", request, mutate)

    def register_tasks(self, tasks: Iterable[TaskSpec], *, op_id: str) -> RuntimeReport:
        tasks = tuple(tasks)
        if any(not isinstance(t, TaskSpec) for t in tasks):
            raise TypeError("tasks must be TaskSpec instances")
        request = {"tasks": [{"task_id": t.task_id, "description": t.description,
                              "dependencies": list(t.dependencies),
                              "required_capabilities": list(t.required_capabilities),
                              "priority": t.priority} for t in tasks]}

        def mutate():
            if self.state.status != CycleStatus.PLANNING:
                raise RuntimeError("task registration requires PLANNING")
            existing = self.state.snapshot().checkpoint.state.get("task_specs", [])
            if not isinstance(existing, list):
                raise RuntimeTransactionError("task_specs state is malformed")
            existing_ids = []
            for record in existing:
                if (not isinstance(record, dict)
                        or not isinstance(record.get("task_id"), str)
                        or not record["task_id"].strip()):
                    raise RuntimeTransactionError("existing task_specs contain a malformed identity")
                existing_ids.append(record["task_id"])
            incoming_ids = [t.task_id for t in tasks]
            if len(incoming_ids) != len(set(incoming_ids)) or set(incoming_ids) & set(existing_ids):
                raise RuntimeError("task IDs must be unique across registration batches")
            revision = self.state.revision
            self.scheduler.add_tasks(tasks)
            try:
                self.state.update_state({"task_specs": existing + list(request["tasks"])},
                                        expected_revision=revision)
            except Exception as exc:
                try:
                    self.scheduler.remove_tasks(incoming_ids)
                except Exception as comp_exc:
                    raise PartialEffectError(
                        "tasks were added to the scheduler but cycle state rejected them "
                        "and compensation failed") from comp_exc
                raise exc
            return {"task_ids": list(incoming_ids), "revision": self.state.revision}

        return self._run(op_id, "register_tasks", request, mutate)

    def dispatch_task(self, task_id: str, *, op_id: str) -> RuntimeReport:
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("task_id must be non-empty")
        if self.agents is None or self.coordinators is None:
            raise RuntimeError("dispatch requires agent and coordinator registries")
        request = {"task_id": task_id.strip()}

        def mutate():
            if self.state.status not in {CycleStatus.DELEGATING, CycleStatus.EXECUTING}:
                raise RuntimeError("dispatch requires DELEGATING (wave 1) or EXECUTING (later waves)")
            specs = {spec.task_id: spec for spec in _task_specs_from_state(self.state)}
            if task_id not in specs:
                raise RuntimeTransactionError(f"task {task_id} is not declared in cycle state")
            try:
                result = dispatch_into_cycle(specs[task_id], state=self.state,
                                             coordinators=self.coordinators,
                                             agents=self.agents, scheduler=self.scheduler)
            except DispatchCompensationError as exc:
                raise PartialEffectError(
                    "dispatch reservation was not fully compensated") from exc
            if not result.reserved:
                raise RuntimeError(f"dispatch rejected: {result.plan.reason}")
            assignment = result.plan.assignment
            return {"task_id": task_id, "assignment_id": assignment.assignment_id,
                    "agent_id": assignment.agent_id,
                    "coordinator_id": result.plan.route.coordinator_id,
                    "revision": self.state.revision}

        return self._run(op_id, "dispatch_task", request, mutate)

    def start_assignment(self, assignment_id: str, *, op_id: str) -> RuntimeReport:
        if not isinstance(assignment_id, str) or not assignment_id.strip():
            raise ValueError("assignment_id must be non-empty")
        request = {"assignment_id": assignment_id.strip()}

        def mutate():
            if self.state.status not in {CycleStatus.DELEGATING, CycleStatus.EXECUTING}:
                raise RuntimeError("starting an assignment requires DELEGATING or EXECUTING")
            snap = self.state.snapshot()
            payload = snap.checkpoint.state
            records = payload.get("dispatch_assignments", [])
            if not isinstance(records, list):
                raise RuntimeTransactionError("dispatch_assignments state is malformed")
            if not any(isinstance(r, dict) and r.get("assignment_id") == assignment_id
                       for r in records):
                raise RuntimeTransactionError(
                    "assignment has no declared dispatch record; refusing to start")
            # Validate the scheduler precondition before any owner is mutated.
            # A later failure must then be a partial effect, never a clean abort.
            declared = next(r for r in records
                            if isinstance(r, dict) and r.get("assignment_id") == assignment_id)
            scheduler_view = self.scheduler.snapshot()
            candidate = [(task_id, task) for task_id, task in scheduler_view.items()
                         if task.get("assignment_id") == assignment_id]
            if len(candidate) != 1 or candidate[0][1].get("status") != "ASSIGNED":
                raise RuntimeTransactionError(
                    "assignment is not in an ASSIGNED scheduler state; refusing to start")
            scheduled_task_id, scheduled = candidate[0]
            if (scheduled_task_id != declared.get("task_id")
                    or scheduled.get("agent_id") != declared.get("agent_id")):
                raise RuntimeTransactionError(
                    "scheduler assignment identity does not match the declared dispatch record")
            if self.state.status == CycleStatus.DELEGATING:
                try:
                    self.state.transition(CycleStatus.EXECUTING,
                                          reason="assignments ready to start",
                                          expected_revision=snap.revision)
                    self.journal.transition(self.state, CycleStatus.EXECUTING,
                                            reason="assignments ready to start")
                except Exception as exc:
                    raise PartialEffectError(
                        "cycle state moved toward EXECUTING but journaling or validation failed") from exc
            try:
                started = self.scheduler.start(assignment_id)
            except Exception as exc:
                raise PartialEffectError(
                    "cycle state changed but the scheduler assignment could not start") from exc
            try:
                snap = self.state.snapshot()
                records = snap.checkpoint.state.get("dispatch_assignments", [])
                updated = []
                matched = False
                for record in records:
                    if isinstance(record, dict) and record.get("assignment_id") == assignment_id:
                        changed = dict(record)
                        changed["status"] = "RUNNING"
                        updated.append(changed)
                        matched = True
                    else:
                        updated.append(record)
                if not matched:
                    raise RuntimeTransactionError(
                        "started assignment is missing from cycle dispatch records")
                prior_ids = snap.checkpoint.state.get("execution_started_assignment_ids", [])
                if not isinstance(prior_ids, list):
                    raise RuntimeTransactionError("execution_started_assignment_ids is malformed")
                self.state.update_state({
                    "dispatch_assignments": updated,
                    "execution_started_assignment_ids": list(dict.fromkeys(
                        prior_ids + [started.assignment_id])),
                }, expected_revision=snap.revision)
            except Exception as exc:
                # Scheduler start cannot be undone safely; surface a partial
                # effect so the operation is left APPLIED, not silently aborted.
                raise PartialEffectError(
                    "scheduler assignment started but cycle state update failed") from exc
            return {"assignment_id": started.assignment_id, "task_id": started.task_id,
                    "agent_id": started.agent_id, "status": started.status.value,
                    "revision": self.state.revision}

        return self._run(op_id, "start_assignment", request, mutate)

    def cancel_task(self, task_id: str, *, op_id: str, reason: str = "") -> RuntimeReport:
        """Cancel a queued task or an untouched reservation and block dependents.

        A started (RUNNING) task cannot be cancelled: its external effect may
        already exist, so it must be resolved through a result instead. An
        untouched reservation is refunded because no work ever began.
        """
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("task_id must be non-empty")
        task_id = task_id.strip()
        reason = reason.strip() if isinstance(reason, str) else ""
        request = {"task_id": task_id, "reason": reason}

        def mutate():
            if self.state.status not in {CycleStatus.DELEGATING, CycleStatus.EXECUTING}:
                raise RuntimeError("cancellation requires DELEGATING or EXECUTING")
            snapshot = self.scheduler.snapshot()
            if task_id not in snapshot:
                raise RuntimeTransactionError(f"task {task_id} is not declared in the scheduler")
            was_assigned = snapshot[task_id]["status"] == TaskStatus.ASSIGNED.value
            # The scheduler is the first owner: a rejected cancellation must
            # leave every other owner untouched.
            self.scheduler.cancel(task_id)
            if was_assigned and self.budget is not None:
                self.budget.refund(steps=1, calls=1)
            snap = self.state.snapshot()
            records = snap.checkpoint.state.get("dispatch_assignments", [])
            if not isinstance(records, list):
                raise PartialEffectError(
                    "cancellation reached the scheduler but cycle state is malformed")
            updated, mutated = [], False
            for entry in records:
                if isinstance(entry, dict) and entry.get("task_id") == task_id:
                    changed = dict(entry)
                    changed["status"] = TaskStatus.CANCELLED.value
                    changed["outcome"] = reason
                    updated.append(changed)
                    mutated = True
                else:
                    updated.append(entry)
            if mutated:
                try:
                    self.state.update_state({"dispatch_assignments": updated},
                                            expected_revision=snap.revision)
                except Exception as exc:
                    raise PartialEffectError(
                        "scheduler cancelled the task but cycle state update failed") from exc
            return {"task_id": task_id, "status": TaskStatus.CANCELLED.value,
                    "was_assigned": was_assigned, "revision": self.state.revision}

        return self._run(op_id, "cancel_task", request, mutate)

    # ------------------------------------------------------------------
    # Multi-wave execution
    # ------------------------------------------------------------------

    def next_wave(self) -> WaveReport:
        """Return the next dispatchable wave; read-only and deterministic."""
        return plan_next_wave(self.state, self.scheduler)

    def dispatch_wave(self, *, op_prefix: str = "op-wave") -> WaveDispatchReport:
        """Reserve the next ready wave, one durable operation per task.

        If a reservation fails, earlier reservations in the wave are already
        committed; the returned ``failed`` entry names the task and the wave is
        retried by calling this method again. Nothing is ever rolled back into a
        state the journal does not describe.
        """
        if not isinstance(op_prefix, str) or not op_prefix.strip():
            raise ValueError("op_prefix must be non-empty")
        wave = self.next_wave()
        dispatched, failed = [], []
        if wave.dispatchable:
            for task_id in wave.ready_task_ids:
                try:
                    report = self.dispatch_task(task_id, op_id=f"{op_prefix}-{task_id}")
                except Exception as exc:
                    failed.append((task_id, f"{type(exc).__name__}: {exc}"))
                    # Stop: a failed store boundary must not be followed by more
                    # mutations in the same wave.
                    break
                dispatched.append((task_id, report.payload.get("assignment_id")))
        return WaveDispatchReport(tuple(dispatched), tuple(failed), wave)

    def start_wave(self, *, op_prefix: str = "op-start-wave") -> WaveStartReport:
        """Start every reserved assignment in deterministic task order."""
        if not isinstance(op_prefix, str) or not op_prefix.strip():
            raise ValueError("op_prefix must be non-empty")
        snapshot = self.scheduler.snapshot()
        pending = sorted((task_id, record["assignment_id"])
                         for task_id, record in snapshot.items()
                         if record["status"] == TaskStatus.ASSIGNED.value)
        started, failed = [], []
        for task_id, assignment_id in pending:
            try:
                self.start_assignment(assignment_id, op_id=f"{op_prefix}-{assignment_id}")
            except Exception as exc:
                failed.append((task_id, f"{type(exc).__name__}: {exc}"))
                break
            started.append((task_id, assignment_id))
        return WaveStartReport(tuple(started), tuple(failed))

    def ingest_result(self, result: AgentResult, *, op_id: str) -> RuntimeReport:
        if not isinstance(result, AgentResult):
            raise TypeError("result must be AgentResult")
        if self.validator is None or self.agents is None:
            raise RuntimeError("result ingestion requires an evidence validator and agent registry")
        request = _result_request(result)

        def mutate() -> dict:
            snap = self.state.snapshot()
            started_ids = snap.checkpoint.state.get("execution_started_assignment_ids", [])
            if not isinstance(started_ids, list):
                raise RuntimeTransactionError("execution_started_assignment_ids is malformed")
            scheduler_view = self.scheduler.snapshot()
            task = scheduler_view.get(result.task_id)
            if task is None:
                raise RuntimeTransactionError("result has no scheduler assignment")
            if task.get("assignment_id") not in started_ids:
                raise RuntimeTransactionError(
                    "result ingestion requires a start record for the assignment")
            if task.get("status") == "ASSIGNED":
                raise RuntimeError("result ingestion requires a started (RUNNING) assignment")
            report = ingest_agent_result(
                result, state=self.state, scheduler=self.scheduler, agents=self.agents,
                evidence_validator=self.validator, journal_bridge=self.journal)
            payload = {
                "accepted": report.accepted,
                "task_id": report.task_id,
                "agent_id": report.agent_id,
                "scheduler_status": (report.scheduler_status.value
                                     if report.scheduler_status is not None else None),
                "validation_errors": list(report.validation_errors),
                "reason": report.reason,
                "revision": self.state.revision,
                "needs_reconciliation": ("integrity review required" in report.reason
                                          or "reconciliation required" in report.reason),
            }
            return payload

        return self._run(op_id, "ingest_result", request, mutate,
                         commit_if=lambda payload: not payload.get("needs_reconciliation"))

    def reflect(self, criteria, *, op_id: str) -> RuntimeReport:
        if self.evidence is None:
            raise RuntimeError("reflection requires an evidence store")
        criteria = tuple(criteria)
        request = {"criteria": [dict(c) if isinstance(c, dict) else c for c in criteria]}

        def mutate():
            report = enter_reflection(self.state, self.evidence, criteria)
            completion = report.verification.completion
            return {
                "entered": report.entered,
                "status": self.state.status.value,
                "verification_complete": bool(completion and completion.complete),
                "unresolved": list(completion.unresolved) if completion else [],
                "revision": self.state.revision,
            }

        return self._run(op_id, "reflect", request, mutate)

    def complete(self, *, op_id: str) -> RuntimeReport:
        request = {}

        def mutate():
            if self.evidence is None:
                raise RuntimeError(
                    "completion requires an evidence store to revalidate the recorded criteria")
            report = complete_cycle(self.state, expected_revision=self.state.revision,
                                    evidence=self.evidence, scheduler=self.scheduler)
            return {"completed": report.completed, "status": self.state.status.value,
                    "reason": report.reason, "revision": self.state.revision}

        return self._run(op_id, "complete_cycle", request, mutate)

    def checkpoint(self, *, op_id: str) -> RuntimeReport:
        request = {"revision": self.state.revision}
        return self._run(op_id, "checkpoint", request,
                         lambda: {"revision": self.state.revision,
                                  "status": self.state.status.value})

    # ------------------------------------------------------------------
    # Durable evidence
    # ------------------------------------------------------------------

    def record_evidence(self, record: EvidenceRecord, *, op_id: str) -> RuntimeReport:
        """Accept one evidence record as a durable operation.

        The record is validated by contract, added without overwriting an
        existing identity, and persisted in the same transaction as the
        checkpoint. A failed write therefore cannot be reported as accepted.
        """
        if not isinstance(record, EvidenceRecord):
            raise TypeError("record must be an EvidenceRecord")
        if self.evidence is None:
            raise RuntimeError("evidence recording requires an evidence store")
        request = {"evidence_id": record.evidence_id, "source": record.source,
                   "status": record.status.value}

        def mutate():
            stored = self.evidence.add(record)
            return {"evidence_id": stored.evidence_id, "status": stored.status.value,
                    "revision": self.state.revision}

        return self._run(op_id, "record_evidence", request, mutate)

    def update_evidence_status(self, evidence_id: str, status: EvidenceStatus, *,
                               op_id: str) -> RuntimeReport:
        """Move evidence status along an allowed transition and persist it."""
        if not isinstance(evidence_id, str) or not evidence_id.strip():
            raise ValueError("evidence_id must be non-empty")
        if self.evidence is None:
            raise RuntimeError("evidence update requires an evidence store")
        request = {"evidence_id": evidence_id, "status": EvidenceStatus(status).value}

        def mutate():
            updated = self.evidence.update_status(evidence_id, status)
            return {"evidence_id": updated.evidence_id, "status": updated.status.value,
                    "revision": self.state.revision}

        return self._run(op_id, "update_evidence_status", request, mutate)

    # ------------------------------------------------------------------
    # Validation and recovery
    # ------------------------------------------------------------------

    @staticmethod
    def scheduler_records_from_state(state: CognitiveStateManager) -> dict:
        payload = state.snapshot().checkpoint.state
        specs = payload.get("task_specs", [])
        dispatch = payload.get("dispatch_assignments", [])
        started = payload.get("execution_started_assignment_ids", [])
        if not isinstance(specs, list) or not isinstance(dispatch, list) or not isinstance(started, list):
            raise RuntimeTransactionError("cycle state cannot reconstruct scheduler records")
        spec_ids = {s.get("task_id") for s in specs if isinstance(s, dict)}
        records = {task_id: {"status": "QUEUED", "assignment_id": None,
                             "agent_id": None, "outcome": ""} for task_id in spec_ids}
        by_task = {}
        for assignment in dispatch:
            if not isinstance(assignment, dict):
                raise RuntimeTransactionError("dispatch assignment is not a dict")
            task_id = assignment.get("task_id")
            if task_id not in records:
                raise RuntimeTransactionError(f"dispatch record for undeclared task: {task_id}")
            if task_id in by_task:
                raise RuntimeTransactionError(f"duplicate dispatch record for task: {task_id}")
            by_task[task_id] = assignment
            records[task_id] = {
                "status": assignment.get("status"),
                "assignment_id": assignment.get("assignment_id"),
                "agent_id": assignment.get("agent_id"),
                "outcome": assignment.get("outcome", ""),
            }
        for assignment_id in started:
            matches = [task_id for task_id, record in records.items()
                       if record.get("assignment_id") == assignment_id]
            if not matches:
                raise RuntimeTransactionError(
                    f"started assignment has no dispatch record: {assignment_id}")
        return records

    @classmethod
    def build_scheduler_from_state(cls, state: CognitiveStateManager, *,
                                   max_parallel: int = 1,
                                   budget: Optional[BudgetManager] = None) -> AgentScheduler:
        scheduler = AgentScheduler(max_parallel=max_parallel, budget=budget)
        scheduler.add_tasks(_task_specs_from_state(state))
        scheduler.restore_from_snapshot(cls.scheduler_records_from_state(state))
        return scheduler

    def reconcile(self) -> ReconciliationReport:
        """Read-only cross-check of the durable checkpoint, journal and owners.

        Unlike :meth:`recover`, this compares the *live* owners against the
        durable checkpoint and proposes bookkeeping candidates. It never commits,
        aborts, retries or replays anything.
        """
        return reconcile_checkpoint(store=self.store, cycle_id=self.cycle_id,
                                    state=self.state, scheduler=self.scheduler,
                                    snapshot_validator=self._validate_snapshot)

    @staticmethod
    def _validate_snapshot(payload: dict, checkpoint: CycleCheckpoint,
                           evidence: Optional[EvidenceStore],
                           budget: Optional[BudgetManager]) -> list:
        reasons = []
        state = checkpoint.state
        specs = state.get("task_specs", [])
        if not isinstance(specs, list):
            reasons.append("task_specs is not a list")
            specs = []
        spec_ids = []
        specs_by_id = {}
        for spec in specs:
            if not isinstance(spec, dict):
                reasons.append("task specification is not a dict")
                continue
            task_id = spec.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                reasons.append("task specification has an invalid identity")
                continue
            if task_id in spec_ids:
                reasons.append(f"duplicate task specification: {task_id}")
            spec_ids.append(task_id)
            specs_by_id[task_id] = spec
        declared = set(spec_ids)
        for task_id, spec in specs_by_id.items():
            dependencies = spec.get("dependencies", [])
            if (not isinstance(dependencies, list)
                    or any(not isinstance(dep, str) or not dep.strip() for dep in dependencies)):
                reasons.append(f"task {task_id} has malformed dependencies")
                continue
            if len(set(dependencies)) != len(dependencies):
                reasons.append(f"task {task_id} repeats a dependency")
            missing = sorted(set(dependencies) - declared)
            if missing:
                reasons.append(f"task {task_id} depends on undeclared tasks: {missing}")
        dispatch = state.get("dispatch_assignments", [])
        if not isinstance(dispatch, list):
            reasons.append("dispatch_assignments is not a list")
            dispatch = []
        valid_statuses = {status.value for status in TaskStatus}
        seen_tasks, seen_assignments = set(), set()
        dispatch_by_task = {}
        dispatch_status = {}
        for assignment in dispatch:
            if not isinstance(assignment, dict):
                reasons.append("dispatch assignment is not a dict")
                continue
            task_id = assignment.get("task_id")
            assignment_id = assignment.get("assignment_id")
            agent_id = assignment.get("agent_id")
            status = assignment.get("status")
            if status not in valid_statuses:
                reasons.append(f"dispatch record has an invalid status for task: {task_id}")
            if task_id not in spec_ids:
                reasons.append(f"dispatch record references undeclared task: {task_id}")
            if not isinstance(assignment_id, str) or not assignment_id.strip():
                reasons.append(f"dispatch record has no assignment ID for task: {task_id}")
            elif assignment_id in seen_assignments:
                reasons.append(f"duplicate assignment ID: {assignment_id}")
            else:
                seen_assignments.add(assignment_id)
            if not isinstance(agent_id, str) or not agent_id.strip():
                reasons.append(f"dispatch record has no agent for task: {task_id}")
            if task_id in seen_tasks:
                reasons.append(f"duplicate dispatch record for task: {task_id}")
            else:
                dispatch_by_task[task_id] = assignment
                dispatch_status[task_id] = status
            seen_tasks.add(task_id)
        results = state.get("agent_results", [])
        if not isinstance(results, list):
            reasons.append("agent_results is not a list")
            results = []
        seen_results = set()
        receipts_by_task = {}
        for receipt in results:
            if not isinstance(receipt, dict):
                reasons.append("agent result receipt is not a dict")
                continue
            task_id = receipt.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                reasons.append("agent result receipt has an invalid task ID")
                continue
            if task_id in seen_results:
                reasons.append(f"duplicate agent result receipt: {task_id}")
            else:
                receipts_by_task[task_id] = receipt
            seen_results.add(task_id)
            if task_id not in seen_tasks:
                reasons.append(f"agent result receipt has no dispatch record: {task_id}")
        started = state.get("execution_started_assignment_ids", [])
        if not isinstance(started, list):
            reasons.append("execution_started_assignment_ids is not a list")
            started = []
        started_set = set()
        for assignment_id in started:
            if not isinstance(assignment_id, str) or not assignment_id.strip():
                reasons.append("started assignment IDs must be non-empty strings")
                continue
            if assignment_id in started_set:
                reasons.append(f"duplicate started assignment ID: {assignment_id}")
            started_set.add(assignment_id)
            if assignment_id not in seen_assignments:
                reasons.append(f"started assignment has no dispatch record: {assignment_id}")
        # Cross-check the two owners: a terminal task without a receipt, or a
        # receipt attached to a non-terminal task, means state and scheduler
        # diverged even though each looked individually well-formed.
        for task_id, status in dispatch_status.items():
            assignment_id = dispatch_by_task[task_id].get("assignment_id")
            dependencies = specs_by_id.get(task_id, {}).get("dependencies", [])
            if status in {"ASSIGNED", "RUNNING", "SUCCEEDED", "FAILED"}:
                unmet = [dependency for dependency in dependencies
                         if dispatch_status.get(dependency) != "SUCCEEDED"]
                if unmet:
                    reasons.append(
                        f"task {task_id} is {status} with unsatisfied dependencies: {sorted(unmet)}")
            if status in {"RUNNING", "SUCCEEDED", "FAILED"} and assignment_id not in started_set:
                reasons.append(f"task {task_id} is {status} without a recorded start")
            receipt = receipts_by_task.get(task_id)
            if status in {"SUCCEEDED", "FAILED"}:
                if receipt is None:
                    reasons.append(f"terminal task has no result receipt: {task_id}")
                else:
                    success = str(receipt.get("status", "")).casefold() in {"ok", "success", "completed"}
                    if status == "SUCCEEDED" and not success:
                        reasons.append(f"task {task_id} is SUCCEEDED but its receipt reports failure")
                    elif status == "FAILED" and success:
                        reasons.append(f"task {task_id} is FAILED but its receipt reports success")
        for task_id in receipts_by_task:
            if dispatch_status.get(task_id) not in {"SUCCEEDED", "FAILED"}:
                reasons.append(f"result receipt for non-terminal task: {task_id}")
        if evidence is not None:
            missing = [ref for ref in checkpoint.evidence_ids
                       if evidence.get(ref) is None]
            if missing:
                reasons.append(f"checkpoint references missing evidence: {sorted(missing)}")
        if payload.get("extras", {}).get("budget") is not None and budget is None:
            reasons.append("budget snapshot is present but could not be reconstructed")
        return reasons

    def recover(self) -> RuntimeRecoveryReport:
        """Reconstruct local bookkeeping under an explicit, conservative protocol.

        Ordered steps: inspect durable state, verify journal/operation integrity,
        validate the checkpoint, classify operations, validate evidence, validate
        budget, reconstruct owners, verify invariants, decide. No step executes,
        retries or replays external work.

        Two failure modes are deliberately different:

        * ``restored=False`` means the durable state itself cannot be trusted
          (hash chain, checkpoint checksum/identity, unreadable evidence), so no
          reconstruction is offered.
        * ``restored=True`` with ``needs_reconciliation`` means the checkpoint is
          trustworthy but something else is not (operation rows, evidence
          freshness, budget or owner drift). The checkpoint is restored for
          inspection, yet nothing is finalized and every unresolved finding is
          preserved in ``incomplete_operations`` / ``reasons``.
        """
        reasons: list = []
        findings: list = []
        steps: list = []
        loaded = None

        def step(name: str, verdict: str, detail: str = "") -> None:
            steps.append(recovery_protocol.RecoveryStep(name, verdict, detail))

        def report(*, restored: bool, state=None, evidence=None, budget=None,
                   scheduler=None, committed=(), aborted=(), incomplete=(),
                   revision=None, anchor=None, status=None) -> RuntimeRecoveryReport:
            return RuntimeRecoveryReport(
                restored=restored,
                cycle_id=self.cycle_id,
                status=status,
                revision=revision,
                checkpoint_journal_seq=anchor,
                restored_state=state,
                restored_evidence=evidence,
                restored_budget=budget,
                committed_operations=tuple(committed),
                aborted_operations=tuple(aborted),
                incomplete_operations=tuple(incomplete),
                needs_reconciliation=bool(reasons) or not restored,
                reasons=tuple(reasons),
                restored_scheduler=scheduler,
                checkpoint_generation=loaded.get("generation") if loaded else None,
                protocol=recovery_protocol.ordered(steps),
                classification=recovery_protocol.classification(steps),
                evidence_findings=tuple(findings),
            )

        # -- 1. inspect durable state -------------------------------------
        try:
            self.store.verify()
            loaded = self.store.load_runtime_checkpoint(self.cycle_id)
        except Exception as exc:
            reasons.append(f"journal integrity check failed: {type(exc).__name__}")
            step("inspect_durable_state", recovery_protocol.REFUSED,
                 "durable state could not be read")
            step("decide", recovery_protocol.REFUSED, "no trustworthy durable state")
            return report(restored=False)
        if loaded is None:
            reasons.append("runtime checkpoint is missing; refusing speculative recovery")
            step("inspect_durable_state", recovery_protocol.REFUSED, "no runtime checkpoint")
            step("decide", recovery_protocol.REFUSED, "no runtime checkpoint")
            return report(restored=False)
        step("inspect_durable_state", recovery_protocol.OK,
             f"generation {loaded.get('generation')} anchored at journal "
             f"{loaded.get('journal_seq')}")

        # -- 2. verify journal / operation integrity ----------------------
        integrity = verify_operation_journal(self.store, cycle_id=self.cycle_id)
        if integrity.consistent:
            step("verify_integrity", recovery_protocol.OK,
                 f"{integrity.operations_checked} operations match the journal")
        else:
            for issue in integrity.issues:
                reasons.append(f"journal/operation integrity {issue.code}: {issue.detail}")
            step("verify_integrity", recovery_protocol.INCOMPLETE,
                 ", ".join(sorted(set(integrity.codes))))

        # -- 3. validate the checkpoint -----------------------------------
        payload = loaded["payload"]
        try:
            checkpoint = CycleCheckpoint.from_dict(payload["checkpoint"])
            revision = payload["revision"]
            if checkpoint.cycle_id != self.cycle_id:
                raise ValueError("cycle identity mismatch")
            if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
                raise ValueError("revision is invalid")
        except Exception as exc:
            reasons.insert(0, f"runtime checkpoint is invalid: {type(exc).__name__}")
            step("validate_checkpoint", recovery_protocol.REFUSED,
                 f"checkpoint is invalid: {type(exc).__name__}")
            step("decide", recovery_protocol.REFUSED, "checkpoint is invalid")
            return report(restored=False, anchor=loaded.get("journal_seq"))
        extras = payload.get("extras") if isinstance(payload.get("extras"), dict) else {}
        step("validate_checkpoint", recovery_protocol.OK,
             f"revision {revision}, status {checkpoint.status.value}")

        # -- 4. classify operations ---------------------------------------
        committed, aborted, incomplete = [], [], []
        finalize = []
        try:
            operations = self.store.operations(cycle_id=self.cycle_id)
        except Exception as exc:
            reasons.append(f"operation log is unreadable: {type(exc).__name__}")
            operations = []
        prepare_seqs = [op["prepare_seq"] for op in operations]
        if prepare_seqs != sorted(prepare_seqs) or len(prepare_seqs) != len(set(prepare_seqs)):
            reasons.append("operation sequence is not strictly increasing")
        for op in operations:
            state_name = op["state"]
            result = op.get("result") or {}
            op_revision = result.get("revision")
            if state_name == "COMMITTED":
                committed.append(op["op_id"])
                if op["prepare_seq"] > loaded["journal_seq"]:
                    reasons.append(
                        f"committed operation {op['op_id']} is newer than the durable checkpoint")
                if (isinstance(op_revision, int) and not isinstance(op_revision, bool)
                        and op_revision > revision):
                    reasons.append(
                        f"committed operation {op['op_id']} is newer than the checkpoint revision")
            elif state_name == "ABORTED":
                aborted.append(op["op_id"])
            elif state_name == "PREPARED":
                incomplete.append(op["op_id"])
                reasons.append(f"operation {op['op_id']} was prepared but never applied")
            elif state_name == "APPLIED":
                already_durable = (op.get("applied_seq") is not None
                                   and op["applied_seq"] <= loaded["journal_seq"])
                # The snapshot must also be at or beyond the revision the
                # operation recorded; otherwise the anchor is newer but the
                # state predates the effect.
                if (not isinstance(op_revision, int) or isinstance(op_revision, bool)
                        or op_revision > revision):
                    already_durable = False
                if already_durable and not result.get("needs_reconciliation"):
                    finalize.append(op)
                else:
                    incomplete.append(op["op_id"])
                    reasons.append(
                        f"operation {op['op_id']} was applied but not durably committed")
            else:
                incomplete.append(op["op_id"])
                reasons.append(f"operation {op['op_id']} has an unknown state")
        step("classify_operations", recovery_protocol.OK,
             f"{len(committed)} committed, {len(aborted)} aborted, "
             f"{len(incomplete)} unresolved, {len(finalize)} finalization candidate(s)")

        # -- 5. validate evidence -----------------------------------------
        try:
            durable_evidence = self.store.load_evidence(self.cycle_id)
        except Exception as exc:
            evidence_error = f"durable evidence is unreadable: {type(exc).__name__}"
            reasons.append(evidence_error)
            step("validate_evidence", recovery_protocol.REFUSED, evidence_error)
            step("decide", recovery_protocol.REFUSED, "evidence cannot be trusted")
            return report(restored=False, revision=revision,
                          anchor=loaded["journal_seq"], status=checkpoint.status)
        evidence_issues, findings, evidence_store = evidence_health(
            checkpoint,
            checkpoint.state if isinstance(checkpoint.state, dict) else {},
            extras, durable=durable_evidence)
        for issue in evidence_issues:
            if issue not in reasons:
                reasons.append(issue)
        step("validate_evidence",
             recovery_protocol.INCOMPLETE if evidence_issues else recovery_protocol.OK,
             "; ".join(evidence_issues) if evidence_issues
             else "evidence references resolve against the durable store")

        # -- 6. validate budget -------------------------------------------
        budget = None
        budget_issues = []
        if extras.get("budget") is not None:
            try:
                budget = BudgetManager.from_snapshot(extras["budget"])
            except Exception as exc:
                budget_issues.append(f"budget snapshot is invalid: {type(exc).__name__}")
        budget_issues = list(dict.fromkeys(budget_issues + list(_check_budget(extras))))
        for issue in budget_issues:
            if issue not in reasons:
                reasons.append(issue)
        step("validate_budget",
             recovery_protocol.INCOMPLETE if budget_issues else recovery_protocol.OK,
             "; ".join(budget_issues) if budget_issues else "budget usage is within limits")

        # -- 7. reconstruct owners ----------------------------------------
        restored_state = CognitiveStateManager.from_checkpoint(checkpoint, revision=revision)
        restored_scheduler = None
        scheduler_error = None
        try:
            scheduler_extras = extras.get("scheduler")
            max_parallel = 1
            if isinstance(scheduler_extras, dict):
                max_parallel = scheduler_extras.get("max_parallel", 1)
            if (isinstance(max_parallel, bool) or not isinstance(max_parallel, int)
                    or not 1 <= max_parallel <= 5):
                raise ValueError("scheduler max_parallel is invalid")
            restored_scheduler = self.build_scheduler_from_state(
                restored_state, max_parallel=max_parallel, budget=budget)
        except Exception as exc:
            scheduler_error = (
                "scheduler bookkeeping could not be reconstructed: "
                f"{type(exc).__name__}")
            reasons.append(scheduler_error)
        step("reconstruct_owners",
             recovery_protocol.INCOMPLETE if scheduler_error else recovery_protocol.OK,
             scheduler_error or "state and scheduler reconstructed from the checkpoint")

        # -- 8. verify invariants -----------------------------------------
        invariant_issues = []
        if restored_scheduler is not None and evidence_store is not None:
            try:
                check = check_invariants(
                    state=restored_state, scheduler=restored_scheduler,
                    budget=budget, evidence=evidence_store)
                invariant_issues = [f"{issue.code}: {issue.detail}"
                                    for issue in check.issues]
            except Exception as exc:
                invariant_issues = [f"invariant check failed: {type(exc).__name__}"]
        snapshot_reasons = self._validate_snapshot(
            payload, checkpoint, evidence_store, budget)
        invariant_issues = list(dict.fromkeys(invariant_issues + snapshot_reasons))
        for issue in invariant_issues:
            if issue not in reasons:
                reasons.append(issue)
        step("verify_invariants",
             recovery_protocol.INCOMPLETE if invariant_issues else recovery_protocol.OK,
             "; ".join(invariant_issues) if invariant_issues
             else "cross-owner invariants hold")
        try:
            trailing = [event for event in self.store.events(
                            cycle_id=self.cycle_id, after_seq=loaded["journal_seq"])
                        if event.get("event_type") not in ENVELOPE_EVENTS]
        except Exception as exc:
            reasons.append(f"journal tail is unreadable: {type(exc).__name__}")
            trailing = []
        if trailing:
            reasons.append("journal advanced beyond the durable checkpoint")

        try:
            reconciliation = reconcile_checkpoint(
                store=self.store, cycle_id=self.cycle_id,
                state=restored_state, scheduler=restored_scheduler,
                snapshot_validator=self._validate_snapshot)
        except Exception as exc:
            reasons.append(f"reconciliation is unavailable: {type(exc).__name__}")
        else:
            for issue in reconciliation.issues:
                if issue not in reasons:
                    reasons.append(issue)

        # -- 9. decide -----------------------------------------------------
        allow_finalize = not reasons
        for op in finalize:
            if not allow_finalize:
                if op["op_id"] not in incomplete:
                    incomplete.append(op["op_id"])
                reasons.append(
                    f"operation {op['op_id']} was applied but is not safe to finalize "
                    "while recovery findings remain")
                continue
            try:
                self.store.commit_operation(op["op_id"])
            except Exception as exc:
                incomplete.append(op["op_id"])
                reasons.append(
                    f"operation {op['op_id']} could not be finalized: {type(exc).__name__}")
            else:
                committed.append(op["op_id"])
                step("decide", recovery_protocol.FINALIZED,
                     f"finalized {op['op_id']} as bookkeeping only")
        if not reasons:
            self._generation = loaded["generation"]
            if not any(step_.verdict == recovery_protocol.FINALIZED for step_ in steps):
                step("decide", recovery_protocol.OK, "cycle state is consistent")
        else:
            step("decide", recovery_protocol.INCOMPLETE,
                 f"{len(reasons)} unresolved finding(s) preserved")

        return report(
            restored=True, state=restored_state, evidence=evidence_store,
            budget=budget, scheduler=restored_scheduler,
            committed=committed, aborted=aborted, incomplete=incomplete,
            revision=revision, anchor=loaded["journal_seq"],
            status=restored_state.status)
