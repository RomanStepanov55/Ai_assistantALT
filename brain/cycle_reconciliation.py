"""Read-only composition boundary for cycle consistency and reconciliation planning.

This module reports whether a cycle snapshot is structurally safe to inspect further.
It never mutates stores, resumes execution, repairs records, or infers external outcomes.
"""
from dataclasses import dataclass

from .cycle_consistency import inspect_cycle_consistency
from .reconciliation_planner import plan_reconciliation


@dataclass(frozen=True)
class CycleReconciliationReport:
    consistent: bool
    inspection_required: bool
    issue_count: int
    consistency_report: object
    plan: object
    recommendation: str


def reconcile_cycle_snapshot(state_snapshot, scheduler_snapshot):
    """Compose diagnostics and a conservative plan for operator review."""
    consistency = inspect_cycle_consistency(state_snapshot, scheduler_snapshot)
    plan = plan_reconciliation(state_snapshot, scheduler_snapshot)
    if consistency.consistent:
        recommendation = "NO_RECONCILIATION_REQUIRED"
    else:
        recommendation = "STOP_AND_REVIEW_PLAN"
    return CycleReconciliationReport(
        consistent=consistency.consistent,
        inspection_required=not consistency.consistent,
        issue_count=len(consistency.issues),
        consistency_report=consistency,
        plan=plan,
        recommendation=recommendation,
    )
