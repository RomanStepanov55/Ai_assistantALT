"""Deterministic registry and capability-based routing for ACA coordinators.

Routing is declarative only: it does not dispatch tasks or execute agent code.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from .task_orchestrator import TaskSpec


@dataclass(frozen=True)
class CoordinatorDescriptor:
    coordinator_id: str
    domain: str
    capabilities: tuple = ()
    enabled: bool = True
    priority: int = 0

    def __post_init__(self):
        for name in ("coordinator_id", "domain"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
            object.__setattr__(self, name, value.strip())
        if not isinstance(self.capabilities, (tuple, list)) or any(not isinstance(c, str) or not c.strip() for c in self.capabilities):
            raise ValueError("capabilities must be non-empty strings")
        object.__setattr__(self, "capabilities", tuple(sorted(set(c.strip() for c in self.capabilities))))
        if not isinstance(self.enabled, bool):
            raise ValueError("enabled must be bool")
        if isinstance(self.priority, bool) or not isinstance(self.priority, int):
            raise ValueError("priority must be integer")


@dataclass(frozen=True)
class RouteDecision:
    task_id: str
    coordinator_id: Optional[str]
    matched_capabilities: tuple
    reason: str


class CoordinatorRegistry:
    """Resolve tasks to the best enabled coordinator without executing anything."""

    def __init__(self):
        self._items = {}

    def register(self, descriptor: CoordinatorDescriptor):
        if not isinstance(descriptor, CoordinatorDescriptor):
            raise TypeError("descriptor must be CoordinatorDescriptor")
        if descriptor.coordinator_id in self._items:
            raise ValueError(f"coordinator already registered: {descriptor.coordinator_id}")
        self._items[descriptor.coordinator_id] = descriptor
        return descriptor

    def get(self, coordinator_id: str) -> Optional[CoordinatorDescriptor]:
        return self._items.get(coordinator_id)

    def enabled(self) -> tuple:
        return tuple(sorted((c for c in self._items.values() if c.enabled), key=lambda c: c.coordinator_id))

    def route(self, task: TaskSpec) -> RouteDecision:
        if not isinstance(task, TaskSpec):
            raise TypeError("task must be TaskSpec")
        required = set(task.required_capabilities)
        candidates = [c for c in self.enabled() if required.issubset(set(c.capabilities))]
        if not candidates:
            return RouteDecision(task.task_id, None, (), "no enabled coordinator covers all required capabilities")
        candidates.sort(key=lambda c: (-c.priority, c.coordinator_id))
        chosen = candidates[0]
        return RouteDecision(task.task_id, chosen.coordinator_id, tuple(sorted(required)), "capability match; priority then ID tie-break")

    def capable(self, capability: str) -> tuple:
        if not isinstance(capability, str) or not capability.strip():
            raise ValueError("capability must be non-empty")
        return tuple(c for c in self.enabled() if capability.strip() in c.capabilities)
