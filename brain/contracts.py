"""Small, dependency-free contracts for the future ACA cognitive kernel.

These types validate data boundaries; they are not yet wired into legacy runtime.
Serialization is explicit and versioned to make checkpoint migrations deliberate.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


CONTRACT_VERSION = 1


class CycleStatus(str, Enum):
    CREATED = "CREATED"
    UNDERSTANDING = "UNDERSTANDING"
    RETRIEVING = "RETRIEVING"
    REASONING = "REASONING"
    PLANNING = "PLANNING"
    DELEGATING = "DELEGATING"
    EXECUTING = "EXECUTING"
    VERIFYING = "VERIFYING"
    REFLECTING = "REFLECTING"
    COMPLETED = "COMPLETED"
    WAITING = "WAITING"
    PAUSED = "PAUSED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    RECOVERING = "RECOVERING"


class EvidenceStatus(str, Enum):
    UNVERIFIED = "UNVERIFIED"
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    INCONCLUSIVE = "INCONCLUSIVE"
    EXPIRED = "EXPIRED"


def _nonempty(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def _confidence(value: Optional[float]) -> Optional[float]:
    if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1):
        raise ValueError("confidence must be None or a number in [0, 1]")
    return float(value) if value is not None else None


@dataclass
class Claim:
    text: str
    evidence_refs: List[str] = field(default_factory=list)
    confidence: Optional[float] = None

    def __post_init__(self):
        self.text = _nonempty(self.text, "claim text")
        if not isinstance(self.evidence_refs, (list, tuple)) or any(not isinstance(x, str) or not x.strip() for x in self.evidence_refs):
            raise ValueError("evidence_refs must be a sequence of non-empty strings")
        self.evidence_refs = [x.strip() for x in self.evidence_refs]
        self.confidence = _confidence(self.confidence)


@dataclass
class AgentResult:
    agent_id: str
    task_id: str
    status: str
    claims: List[Claim] = field(default_factory=list)
    evidence_refs: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    uncertainties: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    confidence: Optional[float] = None
    output: Any = None

    def __post_init__(self):
        self.agent_id = _nonempty(self.agent_id, "agent_id")
        self.task_id = _nonempty(self.task_id, "task_id")
        self.status = _nonempty(self.status, "status")
        if not isinstance(self.claims, (list, tuple)):
            raise ValueError("claims must be a sequence")
        self.claims = [c if isinstance(c, Claim) else Claim(**c) for c in self.claims]
        for name in ("evidence_refs", "assumptions", "uncertainties", "errors"):
            value = getattr(self, name)
            if not isinstance(value, (list, tuple)) or any(not isinstance(x, str) for x in value):
                raise ValueError(f"{name} must be a sequence of strings")
            setattr(self, name, list(value))
        self.confidence = _confidence(self.confidence)


@dataclass
class EvidenceRecord:
    evidence_id: str
    source: str
    status: EvidenceStatus = EvidenceStatus.UNVERIFIED
    excerpt: Optional[str] = None
    captured_at: Optional[float] = None
    expires_at: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        self.evidence_id = _nonempty(self.evidence_id, "evidence_id")
        self.source = _nonempty(self.source, "source")
        if not isinstance(self.status, EvidenceStatus):
            self.status = EvidenceStatus(self.status)
        for name, value in (("captured_at", self.captured_at), ("expires_at", self.expires_at)):
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0):
                raise ValueError(f"{name} must be a non-negative number or None")
        if self.expires_at is not None and self.captured_at is not None:
            if self.expires_at < self.captured_at:
                raise ValueError("expires_at must not precede captured_at")
        if not isinstance(self.metadata, dict):
            raise ValueError("metadata must be a dict")


@dataclass
class CycleCheckpoint:
    cycle_id: str
    status: CycleStatus
    revision: int = CONTRACT_VERSION
    updated_at: float = 0.0
    goal: str = ""
    completed_step_ids: List[str] = field(default_factory=list)
    pending_step_ids: List[str] = field(default_factory=list)
    evidence_ids: List[str] = field(default_factory=list)
    budget: Dict[str, Any] = field(default_factory=dict)
    state: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        self.cycle_id = _nonempty(self.cycle_id, "cycle_id")
        if not isinstance(self.status, CycleStatus):
            self.status = CycleStatus(self.status)
        if self.revision != CONTRACT_VERSION:
            raise ValueError(f"unsupported checkpoint revision: {self.revision}")
        if isinstance(self.updated_at, bool) or not isinstance(self.updated_at, (int, float)) or self.updated_at < 0:
            raise ValueError("updated_at must be a non-negative number")
        self.goal = _nonempty(self.goal, "goal") if self.goal else ""
        for name in ("completed_step_ids", "pending_step_ids", "evidence_ids"):
            value = getattr(self, name)
            if not isinstance(value, (list, tuple)) or any(not isinstance(x, str) or not x.strip() for x in value):
                raise ValueError(f"{name} must be a sequence of non-empty strings")
            setattr(self, name, [x.strip() for x in value])
        if not isinstance(self.budget, dict) or not isinstance(self.state, dict):
            raise ValueError("budget and state must be dicts")
        if set(self.completed_step_ids) & set(self.pending_step_ids):
            raise ValueError("a step cannot be both completed and pending")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "revision": self.revision,
            "cycle_id": self.cycle_id,
            "status": self.status.value,
            "updated_at": self.updated_at,
            "goal": self.goal,
            "completed_step_ids": list(self.completed_step_ids),
            "pending_step_ids": list(self.pending_step_ids),
            "evidence_ids": list(self.evidence_ids),
            "budget": dict(self.budget),
            "state": dict(self.state),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CycleCheckpoint":
        if not isinstance(data, dict):
            raise TypeError("checkpoint payload must be a dict")
        return cls(**data)
