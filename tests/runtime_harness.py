"""Shared deterministic fixtures for runtime reliability tests.

Only local, in-memory/no-network components are constructed. No agent code is
executed; ``RUNNING`` means an assignment was explicitly started.
"""
from types import SimpleNamespace

from brain.agent_protocol import AgentDescriptor, AgentRegistry
from brain.budget_manager import BudgetLimits, BudgetManager
from brain.cognitive_state_manager import CognitiveStateManager
from brain.contracts import AgentResult, Claim, CycleStatus, EvidenceRecord, EvidenceStatus
from brain.coordinator_registry import CoordinatorDescriptor, CoordinatorRegistry
from brain.cycle_runtime import CycleRuntime
from brain.evidence_store import EvidenceStore
from brain.evidence_validator import EvidenceValidator
from brain.local_event_store import LocalEventStore
from brain.task_orchestrator import AgentScheduler, TaskSpec


def build_runtime(tmp_path, *, cycle_id="cycle-1", max_parallel=2,
                  limits=None, name="events.db", attach_budget=True):
    store = LocalEventStore(str(tmp_path / name))
    state = CognitiveStateManager.create(cycle_id, "deliver bounded work")
    scheduler = AgentScheduler(max_parallel=max_parallel)
    budget = BudgetManager(limits or BudgetLimits(max_steps=64, max_calls=64, max_tokens=10000))
    evidence = EvidenceStore()
    agents = AgentRegistry()
    agents.register(AgentDescriptor("agent-a", "researcher", ("research",)))
    coordinators = CoordinatorRegistry()
    coordinators.register(CoordinatorDescriptor("coord", "research", ("research",)))
    runtime = CycleRuntime(
        state, scheduler, store, budget=budget if attach_budget else None,
        evidence=evidence, validator=EvidenceValidator(evidence),
        agents=agents, coordinators=coordinators)
    return SimpleNamespace(runtime=runtime, store=store, state=state,
                           scheduler=scheduler, budget=budget, evidence=evidence,
                           agents=agents, coordinators=coordinators, cycle_id=cycle_id)


def advance(runtime, *statuses):
    for index, status in enumerate(statuses):
        runtime.transition(status, op_id=f"op-{status.value.lower()}-{index}")


def to_planning(runtime):
    advance(runtime, CycleStatus.UNDERSTANDING, CycleStatus.REASONING, CycleStatus.PLANNING)


def to_delegating(runtime, tasks=None):
    to_planning(runtime)
    tasks = tasks or [TaskSpec("task-1", "collect facts", required_capabilities=("research",))]
    runtime.register_tasks(tasks, op_id="op-register")
    runtime.transition(CycleStatus.DELEGATING, op_id="op-delegating")
    return tasks


def reserve(runtime, task_id="task-1", op_id="op-dispatch"):
    return runtime.dispatch_task(task_id, op_id=op_id)


def start(runtime, assignment_id, op_id="op-start"):
    return runtime.start_assignment(assignment_id, op_id=op_id)


def evidence_record(evidence, ref="ev-1", *, status=EvidenceStatus.SUPPORTED, **kwargs):
    record = EvidenceRecord(ref, "local-note", status=status,
                            excerpt="local evidence", **kwargs)
    evidence.add(record)
    return record


def success_result(task_id="task-1", refs=("ev-1",)):
    refs = list(refs)
    return AgentResult(agent_id="agent-a", task_id=task_id, status="success",
                       claims=[Claim("fact confirmed", refs)], evidence_refs=refs)


def criteria(task_ids=("task-1",), refs=("ev-1",)):
    return [{"id": "c1", "description": "fact delivered",
             "evidence_refs": list(refs), "agent_result_ids": list(task_ids)}]
