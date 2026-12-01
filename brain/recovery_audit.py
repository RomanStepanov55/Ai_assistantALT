"""Read-only composition audit for checkpoint replay and reconciliation.

This combines validated recovery candidate reconstruction, cycle/scheduler
integrity, result-commit and journal commit-sequence inspection. It never mutates
live state, scheduler or journal, and never authorizes execution or resume.
"""
from dataclasses import dataclass

from .recovery_manager import RecoveryManager
from .cycle_integrity_audit import audit_cycle_integrity
from .cycle_reconciliation import reconcile_cycle_snapshot
from .journal_commit_inspector import inspect_journal_result_commits


@dataclass(frozen=True)
class RecoveryAuditReport:
    cycle_id: str
    recovery_candidate: object
    integrity_audit: object
    reconciliation: object
    journal_commit_report: object
    ready_for_operator_review: bool
    blockers: tuple
    recommendation: str


def audit_recovery_path(state_snapshot, scheduler_snapshot, journal_store, *,
                        cycle_id: str, recovery_manager=None):
    """Build a candidate and diagnostics; errors become conservative blockers."""
    if not isinstance(cycle_id, str) or not cycle_id.strip():
        raise ValueError("cycle_id must be non-empty")
    blockers=[]
    candidate=None
    manager=recovery_manager or RecoveryManager()
    try:
        candidate=manager.recover(journal_store, cycle_id)
    except Exception as exc:
        blockers.append(("RECOVERY_CANDIDATE_FAILED", type(exc).__name__))
    try:
        journal_report=inspect_journal_result_commits(journal_store, cycle_id=cycle_id)
    except Exception as exc:
        journal_report=None
        blockers.append(("JOURNAL_COMMIT_AUDIT_FAILED", type(exc).__name__))
    try:
        integrity=audit_cycle_integrity(state_snapshot, scheduler_snapshot)
        reconciliation=reconcile_cycle_snapshot(state_snapshot, scheduler_snapshot)
    except Exception as exc:
        integrity=None
        reconciliation=None
        blockers.append(("CYCLE_INTEGRITY_AUDIT_FAILED", type(exc).__name__))
    if candidate is not None and candidate.get("needs_reconciliation"):
        blockers.append(("RECOVERED_CYCLE_REQUIRES_RECONCILIATION", "candidate indicates interrupted execution"))
    if journal_report is not None and journal_report.pending:
        blockers.append(("PENDING_JOURNAL_RESULT_COMMITS", tuple(journal_report.pending)))
    if journal_report is not None and journal_report.issues:
        blockers.append(("JOURNAL_COMMIT_SEQUENCE_ISSUES", tuple(i.code for i in journal_report.issues)))
    if integrity is not None and not integrity.consistent:
        blockers.append(("CYCLE_INTEGRITY_CONFLICTS", integrity.issue_codes))
    ready=not blockers
    return RecoveryAuditReport(
        cycle_id, candidate, integrity, reconciliation, journal_report,
        ready, tuple(blockers),
        "REVIEW_CLEAR_AUDIT_BEFORE_ANY_RESUME" if ready else "STOP_AND_HUMAN_REVIEW",
    )
