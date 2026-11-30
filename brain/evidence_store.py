"""Local evidence registry with provenance-aware IDs for ACA foundation."""
from __future__ import annotations

from copy import deepcopy
from typing import Dict, Iterable, Optional

from .contracts import EvidenceRecord, EvidenceStatus


class EvidenceConflict(ValueError):
    pass


class EvidenceStore:
    """Stores evidence records and exposes defensive copies; no persistence yet."""

    def __init__(self):
        self._records: Dict[str, EvidenceRecord] = {}

    def add(self, record: EvidenceRecord, *, replace: bool = False) -> EvidenceRecord:
        if not isinstance(record, EvidenceRecord):
            raise TypeError("record must be an EvidenceRecord")
        if record.evidence_id in self._records and not replace:
            raise EvidenceConflict(f"evidence ID already exists: {record.evidence_id}")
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
