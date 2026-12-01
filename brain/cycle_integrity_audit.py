"""Unified read-only audit for scheduler/cycle and result-receipt consistency."""
from dataclasses import dataclass

from .cycle_consistency import inspect_cycle_consistency
from .result_commit_inspector import inspect_result_commit


@dataclass(frozen=True)
class CycleIntegrityAudit:
    consistent: bool
    issue_count: int
    consistency: object
    result_commit: object
    issue_codes: tuple
    recommendation: str


def audit_cycle_integrity(state_snapshot, scheduler_snapshot):
    """Combine independent diagnostics without repairing or changing cycle state."""
    consistency=inspect_cycle_consistency(state_snapshot,scheduler_snapshot)
    result_commit=inspect_result_commit(state_snapshot,scheduler_snapshot)
    codes=tuple([i.code for i in consistency.issues]+[i.code for i in result_commit.issues])
    consistent=consistency.consistent and result_commit.consistent
    recommendation="NO_REVIEW_REQUIRED" if consistent else "STOP_AND_REVIEW"
    return CycleIntegrityAudit(consistent,len(codes),consistency,result_commit,codes,recommendation)
