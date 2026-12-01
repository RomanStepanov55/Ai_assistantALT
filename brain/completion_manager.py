"""Bounded criteria-based completion evaluation for the ACA foundation.

This is a deterministic gate, not a truth oracle. Criteria must be explicitly
provided and evidence/claims are checked by caller-supplied references.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List
import time

from .contracts import EvidenceStatus, AgentResult
from .evidence_store import EvidenceStore


@dataclass(frozen=True)
class CriterionResult:
    criterion_id: str
    met: bool
    reason: str
    evidence_refs: tuple = ()


@dataclass(frozen=True)
class CompletionReport:
    complete: bool
    results: tuple
    unresolved: tuple


class CompletionManager:
    """Evaluate explicit criteria against a local evidence registry."""

    def __init__(self, evidence_store: EvidenceStore):
        if not isinstance(evidence_store, EvidenceStore):
            raise TypeError("evidence_store must be an EvidenceStore")
        self._evidence = evidence_store

    def evaluate(self, criteria: Iterable[dict], *, agent_results: Iterable[AgentResult] = (),
                 require_evidence: bool = True, now: float | None = None) -> CompletionReport:
        if not isinstance(criteria, (list, tuple)):
            raise TypeError("criteria must be a list or tuple")
        if now is not None and (isinstance(now, bool) or not isinstance(now, (int, float)) or now < 0):
            raise ValueError("now must be a non-negative number or None")
        effective_now = time.time() if now is None else now
        results = []
        unresolved = []
        known_results = list(agent_results)
        for criterion in criteria:
            if not isinstance(criterion, dict):
                raise TypeError("each criterion must be a dict")
            cid = criterion.get("id")
            description = criterion.get("description")
            refs = criterion.get("evidence_refs", [])
            result_ids = criterion.get("agent_result_ids", [])
            if not isinstance(cid, str) or not cid.strip():
                raise ValueError("criterion id must be non-empty")
            if not isinstance(description, str) or not description.strip():
                raise ValueError("criterion description must be non-empty")
            if not isinstance(refs, (list, tuple)) or any(not isinstance(x, str) or not x.strip() for x in refs):
                raise ValueError("evidence_refs must be a sequence of non-empty strings")
            if not isinstance(result_ids, (list, tuple)) or any(not isinstance(x, str) or not x.strip() for x in result_ids):
                raise ValueError("agent_result_ids must be a sequence of non-empty strings")
            missing = []
            valid_evidence = []
            for ref in refs:
                record = self._evidence.get(ref)
                if record is None:
                    missing.append(f"unknown evidence: {ref}")
                elif record.expires_at is not None and record.expires_at <= effective_now:
                    # Expiry is evaluated at the supplied time; an expired
                    # record keeps its stored status but cannot satisfy a gate.
                    missing.append(f"evidence expired: {ref}")
                elif record.status != EvidenceStatus.SUPPORTED:
                    missing.append(f"evidence not supported: {ref} ({record.status.value})")
                else:
                    valid_evidence.append(ref)
            matches = [r for r in known_results if r.task_id in result_ids or r.agent_id in result_ids]
            if result_ids and not matches:
                missing.append("no matching agent result")
            if any(r.status.lower() not in {"ok", "success", "completed"} for r in matches):
                missing.append("matching agent result is not successful")
            if require_evidence and not refs:
                missing.append("criterion has no evidence references")
            met = not missing
            reason = "criteria references validated" if met else "; ".join(missing)
            item = CriterionResult(cid.strip(), met, reason, tuple(valid_evidence))
            results.append(item)
            if not met:
                unresolved.append(cid.strip())
        return CompletionReport(bool(results) and not unresolved, tuple(results), tuple(unresolved))
