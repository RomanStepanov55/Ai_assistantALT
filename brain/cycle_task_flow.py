"""Composition facade for scheduling and starting declared cycle tasks.

This connects the existing routing/scheduler primitives to cycle state. It still
does not execute agent code: RUNNING means an explicit assignment was started
and awaits an external executor/result boundary.
"""
from dataclasses import dataclass
from .contracts import CycleStatus
from .cognitive_state_manager import CognitiveStateManager
from .agent_protocol import AgentRegistry
from .coordinator_registry import CoordinatorRegistry
from .task_orchestrator import AgentScheduler,TaskSpec
from .cycle_dispatch import dispatch_into_cycle
from .cycle_kernel import CycleKernel


@dataclass(frozen=True)
class TaskBatchReport:
    added: tuple
    dispatched: tuple
    rejected: tuple
    started: tuple
    state_revision: int


class CycleTaskFlow:
    def __init__(self,state:CognitiveStateManager,scheduler:AgentScheduler,
                 coordinators:CoordinatorRegistry,agents:AgentRegistry,*,kernel:CycleKernel|None=None):
        if not isinstance(state,CognitiveStateManager): raise TypeError("state must be CognitiveStateManager")
        if not isinstance(scheduler,AgentScheduler): raise TypeError("scheduler must be AgentScheduler")
        if not isinstance(coordinators,CoordinatorRegistry): raise TypeError("coordinators must be CoordinatorRegistry")
        if not isinstance(agents,AgentRegistry): raise TypeError("agents must be AgentRegistry")
        if kernel is not None and not isinstance(kernel,CycleKernel): raise TypeError("kernel must be CycleKernel or None")
        if kernel is not None and kernel.state is not state: raise ValueError("kernel must own the same state instance")
        self.state=state;self.scheduler=scheduler;self.coordinators=coordinators;self.agents=agents;self.kernel=kernel

    def add_tasks(self,tasks):
        if self.state.status!=CycleStatus.PLANNING:
            raise RuntimeError("task registration requires PLANNING")
        tasks=list(tasks)
        existing=self.state.snapshot().checkpoint.state.get("task_specs", [])
        if not isinstance(existing,list):
            raise RuntimeError("task_specs state is malformed")
        existing_ids=[]
        for record in existing:
            if not isinstance(record,dict) or not isinstance(record.get("task_id"),str) or not record["task_id"].strip():
                raise RuntimeError("existing task_specs contain a malformed task identity")
            existing_ids.append(record["task_id"])
        incoming_ids=[t.task_id for t in tasks]
        if len(incoming_ids)!=len(set(incoming_ids)) or set(incoming_ids)&set(existing_ids):
            raise RuntimeError("task IDs must be unique across task-flow batches")
        serialized=[{"task_id":t.task_id,"description":t.description,
          "dependencies":list(t.dependencies),"required_capabilities":list(t.required_capabilities),
          "priority":t.priority} for t in tasks]
        revision=self.state.revision
        self.scheduler.add_tasks(tasks)
        self.state.update_state({"task_specs":existing+serialized},expected_revision=revision)
        return tuple(t.task_id for t in tasks)

    def dispatch_ready(self,*,capabilities=None):
        # Wave 1 is reserved in DELEGATING; later waves are reserved while the
        # cycle is already EXECUTING. The scheduler still enforces dependencies.
        if self.state.status not in {CycleStatus.DELEGATING,CycleStatus.EXECUTING}:
            raise RuntimeError("dispatch requires DELEGATING or EXECUTING")
        caps=set(capabilities or ())
        if capabilities is None:
            caps={c for a in self.agents.enabled() for c in a.capabilities}
        ready=self.scheduler.ready_tasks(capabilities=caps)
        dispatched=[];rejected=[]
        for task in ready:
            result=dispatch_into_cycle(task,state=self.state,coordinators=self.coordinators,
              agents=self.agents,scheduler=self.scheduler)
            (dispatched if result.reserved else rejected).append(result)
        return tuple(dispatched),tuple(rejected)

    def start_reserved(self):
        if self.state.status not in {CycleStatus.DELEGATING,CycleStatus.EXECUTING}:
            raise RuntimeError("starting assignments requires DELEGATING or EXECUTING")
        snapshot=self.scheduler.snapshot()
        ids=[v["assignment_id"] for v in snapshot.values() if v["status"]=="ASSIGNED"]
        started=[]
        if ids and self.state.status==CycleStatus.DELEGATING:
            if self.kernel is not None:
                self.kernel.transition(CycleStatus.EXECUTING,reason="assignments ready to start",
                                      expected_revision=self.state.revision)
            else:
                self.state.transition(CycleStatus.EXECUTING,reason="assignments ready to start",
                                     expected_revision=self.state.revision)
        for aid in ids:
            started.append(self.scheduler.start(aid))
        if started:
            snap=self.state.snapshot()
            payload=snap.checkpoint.state
            records=payload.get("dispatch_assignments", [])
            if not isinstance(records,list):
                raise RuntimeError("dispatch_assignments state is malformed after scheduler start")
            started_ids={a.assignment_id for a in started}
            updated=[]
            matched=set()
            for record in records:
                if isinstance(record,dict) and record.get("assignment_id") in started_ids:
                    changed=dict(record); changed["status"]="RUNNING"
                    updated.append(changed); matched.add(changed["assignment_id"])
                else:
                    updated.append(record)
            if matched != started_ids:
                raise RuntimeError("started scheduler assignments do not match cycle dispatch records; integrity review required")
            prior_ids=payload.get("execution_started_assignment_ids", [])
            if not isinstance(prior_ids,list):
                raise RuntimeError("execution_started_assignment_ids state is malformed")
            self.state.update_state({"dispatch_assignments":updated,
                "execution_started_assignment_ids":list(dict.fromkeys(prior_ids+[a.assignment_id for a in started]))},
                expected_revision=snap.revision)
        return tuple(started)
