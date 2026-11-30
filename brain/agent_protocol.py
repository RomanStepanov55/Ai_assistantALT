"""Registry and boundary validation for ACA agent identities and result payloads.

No agent execution or model loading is performed by this module.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from .contracts import AgentResult, Claim


@dataclass(frozen=True)
class AgentDescriptor:
    agent_id: str
    role: str
    capabilities: tuple = ()
    enabled: bool = True
    max_concurrent_tasks: int = 1

    def __post_init__(self):
        for name in ("agent_id", "role"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
            object.__setattr__(self, name, value.strip())
        if not isinstance(self.capabilities, (tuple, list)) or any(not isinstance(x,str) or not x.strip() for x in self.capabilities):
            raise ValueError("capabilities must be non-empty strings")
        object.__setattr__(self, "capabilities", tuple(sorted(set(x.strip() for x in self.capabilities))))
        if not isinstance(self.enabled,bool):
            raise ValueError("enabled must be bool")
        if isinstance(self.max_concurrent_tasks,bool) or not isinstance(self.max_concurrent_tasks,int) or self.max_concurrent_tasks < 1:
            raise ValueError("max_concurrent_tasks must be a positive integer")


@dataclass(frozen=True)
class ResultValidation:
    valid: bool
    errors: tuple


class AgentRegistry:
    def __init__(self):
        self._agents = {}

    def register(self, descriptor: AgentDescriptor):
        if not isinstance(descriptor,AgentDescriptor):
            raise TypeError("descriptor must be AgentDescriptor")
        if descriptor.agent_id in self._agents:
            raise ValueError(f"agent already registered: {descriptor.agent_id}")
        self._agents[descriptor.agent_id]=descriptor
        return descriptor

    def get(self, agent_id: str) -> Optional[AgentDescriptor]:
        return self._agents.get(agent_id)

    def enabled(self) -> tuple:
        return tuple(sorted((a for a in self._agents.values() if a.enabled),key=lambda a:a.agent_id))

    def capable(self, capability: str) -> tuple:
        if not isinstance(capability,str) or not capability.strip():
            raise ValueError("capability must be non-empty")
        return tuple(a for a in self.enabled() if capability.strip() in a.capabilities)


def validate_agent_result(result: AgentResult, *, expected_agent_id: Optional[str]=None,
                          expected_task_id: Optional[str]=None,
                          registered_agent: Optional[AgentDescriptor]=None) -> ResultValidation:
    if not isinstance(result,AgentResult):
        return ResultValidation(False,("result must be AgentResult",))
    errors=[]
    if expected_agent_id and result.agent_id != expected_agent_id:
        errors.append("agent_id mismatch")
    if expected_task_id and result.task_id != expected_task_id:
        errors.append("task_id mismatch")
    if registered_agent is not None:
        if not isinstance(registered_agent,AgentDescriptor):
            errors.append("registered_agent must be AgentDescriptor")
        elif result.agent_id != registered_agent.agent_id:
            errors.append("result agent does not match registered descriptor")
        elif not registered_agent.enabled:
            errors.append("agent is disabled")
    allowed={"ok","success","completed","failed","error","cancelled","blocked"}
    if result.status.casefold() not in allowed:
        errors.append("status is not in the protocol vocabulary")
    if result.status.casefold() in {"failed","error","cancelled","blocked"} and not result.errors:
        errors.append("non-success result should include an error explanation")
    if not isinstance(result.claims,(list,tuple)) or any(not isinstance(c,Claim) for c in result.claims):
        errors.append("claims must contain Claim instances")
    for field in ("evidence_refs","assumptions","uncertainties","errors"):
        value=getattr(result,field,None)
        if not isinstance(value,(list,tuple)) or any(not isinstance(x,str) for x in value):
            errors.append(f"{field} must be a sequence of strings")
    return ResultValidation(not errors,tuple(errors))


def normalize_failure(agent_id: str, task_id: str, error: str) -> AgentResult:
    if not isinstance(error,str) or not error.strip():
        raise ValueError("error must be non-empty")
    return AgentResult(agent_id=agent_id,task_id=task_id,status="failed",errors=[error.strip()])
