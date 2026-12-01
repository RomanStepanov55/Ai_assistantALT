"""Local evidence registry with provenance-aware IDs for ACA foundation.

Evidence identity is immutable; status is the only mutable field and only along
the transitions below. ``EXPIRED`` is terminal on purpose: an expired record
must not be resurrected by a later write, and ``CONTRADICTED`` cannot be
upgraded directly to ``SUPPORTED`` because that would erase a known conflict.
Re-confirming contradicting evidence requires a new record with new provenance.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Dict, Iterable, Optional

from .contracts import EvidenceRecord, EvidenceStatus


class EvidenceConflict(ValueError):
    pass


class EvidenceStatusError(ValueError):
    """An evidence status transition is not allowed from the current status."""


# Keyed by current status. ``None`` entries are impossible because the enum is
# closed, but an unknown status is rejected explicitly in ``update_status``.
_ALLOWED_TRANSITIONS = {
    EvidenceStatus.UNVERIFIED: {
        EvidenceStatus.UNVERIFIED, EvidenceStatus.SUPPORTED,
        EvidenceStatus.CONTRADICTED, EvidenceStatus.INCONCLUSIVE,
        EvidenceStatus.EXPIRED,
    },
    EvidenceStatus.SUPPORTED: {
        EvidenceStatus.SUPPORTED, EvidenceStatus.UNVERIFIED,
        EvidenceStatus.CONTRADICTED, EvidenceStatus.INCONCLUSIVE,
        EvidenceStatus.EXPIRED,
    },
    EvidenceStatus.INCONCLUSIVE: {
        EvidenceStatus.INCONCLUSIVE, EvidenceStatus.UNVERIFIED,
        EvidenceStatus.SUPPORTED, EvidenceStatus.CONTRADICTED,
        EvidenceStatus.EXPIRED,
    },
    EvidenceStatus.CONTRADICTED: {
        EvidenceStatus.CONTRADICTED, EvidenceStatus.UNVERIFIED,
        EvidenceStatus.EXPIRED,
    },
    EvidenceStatus.EXPIRED: {EvidenceStatus.EXPIRED},
}


def allowed_status_transition(current: EvidenceStatus, target: EvidenceStatus) -> bool:
    """Return True when ``current -> target`` preserves evidence history."""
    return target in _ALLOWED_TRANSITIONS.get(current, set())


class EvidenceStore:
    """Stores evidence records and exposes defensive copies."""

    def __init__(self):
        self._records: Dict[str, EvidenceRecord] = {}

    def add(self, record: EvidenceRecord, *, replace: bool = False) -> EvidenceRecord:
        if not isinstance(record, EvidenceRecord):
            raise TypeError("record must be an EvidenceRecord")
        if record.evidence_id in self._records and not replace:
            raise EvidenceConflict(f"evidence ID already exists: {record.evidence_id}")
        if record.evidence_id in self._records and replace:
            # Replacement may not rewrite provenance or ignore an invalidation.
            existing = self._records[record.evidence_id]
            if not allowed_status_transition(existing.status, record.status):
                raise EvidenceStatusError(
                    f"evidence {record.evidence_id} cannot move from "
                    f"{existing.status.value} to {record.status.value}")
        self._records[record.evidence_id] = deepcopy(record)
        return self.get(record.evidence_id)

    def get(self, evidence_id: str) -> Optional[EvidenceRecord]:
        record = self._records.get(evidence_id)
        return deepcopy(record) if record is not None else None

    def update_status(self, evidence_id: str, status: EvidenceStatus) -> EvidenceRecord:
        if evidence_id not in self._records:
            raise KeyError(evidence_id)
        if not isinstance(status, EvidenceStatus):
            status = EvidenceStatus(status)
        current = self._records[evidence_id].status
        if not allowed_status_transition(current, status):
            raise EvidenceStatusError(
                f"evidence {evidence_id} cannot move from {current.value} to {status.value}")
        record = deepcopy(self._records[evidence_id])
        record.status = status
        self._records[evidence_id] = record
        return self.get(evidence_id)

    def validate_refs(self, refs: Iterable[str]) -> bool:
        if not isinstance(refs, (list, tuple, set)):
            raise TypeError("refs must be a sequence")
        return all(isinstance(ref, str) and ref in self._records for ref in refs)

    def list_records(self, *, status: Optional[EvidenceStatus] = None) -> list:
        if status is not None and not isinstance(status, EvidenceStatus):
            status = EvidenceStatus(status)
        records = [r for r in self._records.values() if status is None or r.status == status]
        return [deepcopy(r) for r in records]

    def snapshot(self) -> dict:
        return {key: {
            "evidence_id": record.evidence_id,
            "source": record.source,
            "status": record.status.value,
            "excerpt": record.excerpt,
            "captured_at": record.captured_at,
            "expires_at": record.expires_at,
            "metadata": deepcopy(record.metadata),
        } for key, record in self._records.items()}

    @classmethod
    def from_snapshot(cls, data: dict) -> "EvidenceStore":
        if not isinstance(data, dict):
            raise TypeError("evidence snapshot must be a dict")
        store = cls()
        for key, payload in data.items():
            if not isinstance(payload, dict) or payload.get("evidence_id") != key:
                raise ValueError("invalid evidence snapshot entry")
            record = EvidenceRecord(**payload)
            store.add(record)
        return store
