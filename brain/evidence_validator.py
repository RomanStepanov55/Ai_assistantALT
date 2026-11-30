"""Deterministic claim-to-evidence validation for the ACA foundation."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional

from .contracts import AgentResult, Claim, EvidenceStatus
from .evidence_store import EvidenceStore


@dataclass(frozen=True)
class ClaimValidation:
    claim_text: str
    status: EvidenceStatus
    evidence_refs: tuple
    missing_refs: tuple = ()
    reasons: tuple = ()


@dataclass(frozen=True)
class ValidationReport:
    claims: tuple
    supported_count: int
    blocked_count: int
    unverified_count: int

    @property
    def all_supported(self) -> bool:
        return bool(self.claims) and self.supported_count == len(self.claims)


class EvidenceValidator:
    """Checks reference integrity and statuses; does not assess semantic truth."""

    def __init__(self, store: EvidenceStore):
        if not isinstance(store, EvidenceStore):
            raise TypeError("store must be an EvidenceStore")
        self.store = store

    def validate_claim(self, claim: Claim, *, now: Optional[float] = None) -> ClaimValidation:
        if not isinstance(claim, Claim):
            raise TypeError("claim must be a Claim")
        if now is not None and (isinstance(now, bool) or not isinstance(now, (int, float)) or now < 0):
            raise ValueError("now must be a non-negative number")
        refs = tuple(claim.evidence_refs)
        if not refs:
            return ClaimValidation(claim.text, EvidenceStatus.UNVERIFIED, refs,
                                  reasons=("claim has no evidence references",))
        records = [self.store.get(ref) for ref in refs]
        missing = tuple(ref for ref, record in zip(refs, records) if record is None)
        if missing:
            return ClaimValidation(claim.text, EvidenceStatus.INCONCLUSIVE, refs, missing,
                                  ("one or more evidence records are missing",))
        reasons: List[str] = []
        statuses = [record.status for record in records]
        if now is not None:
            for index, record in enumerate(records):
                if record.expires_at is not None and record.expires_at <= now:
                    statuses[index] = EvidenceStatus.EXPIRED
        if EvidenceStatus.CONTRADICTED in statuses:
            status = EvidenceStatus.CONTRADICTED
            reasons.append("referenced evidence includes a contradicted record")
        elif EvidenceStatus.EXPIRED in statuses:
            status = EvidenceStatus.EXPIRED
            reasons.append("referenced evidence includes an expired record")
        elif all(s == EvidenceStatus.SUPPORTED for s in statuses):
            status = EvidenceStatus.SUPPORTED
        else:
            status = EvidenceStatus.UNVERIFIED
            reasons.append("all references must be marked SUPPORTED")
        return ClaimValidation(claim.text, status, refs, reasons=tuple(reasons))

    def validate_result(self, result: AgentResult, *, now: Optional[float] = None) -> ValidationReport:
        if not isinstance(result, AgentResult):
            raise TypeError("result must be an AgentResult")
        claims = tuple(self.validate_claim(claim, now=now) for claim in result.claims)
        supported = sum(c.status == EvidenceStatus.SUPPORTED for c in claims)
        blocked = sum(c.status in (EvidenceStatus.CONTRADICTED, EvidenceStatus.EXPIRED,
                                   EvidenceStatus.INCONCLUSIVE) for c in claims)
        return ValidationReport(claims, supported, blocked, len(claims) - supported - blocked)
