"""Small integration kernel for guarded cycle transitions and journaling.

This is an integration seam, not an autonomous executor. It coordinates state,
budget snapshots and explicit journal events, and fails closed on journal errors.
"""
from dataclasses import dataclass
from .contracts import CycleStatus
from .cognitive_state_manager import CognitiveStateManager
from .budget_manager import BudgetManager
from .cycle_journal_bridge import CycleJournalBridge


@dataclass(frozen=True)
class KernelTransitionReport:
    transitioned: bool
    status: CycleStatus
    revision: int
    journaled: bool
    reason: str


class CycleKernel:
    def __init__(self,state: CognitiveStateManager,*,budget: BudgetManager|None=None,
                 journal: CycleJournalBridge|None=None):
        if not isinstance(state,CognitiveStateManager):
            raise TypeError("state must be CognitiveStateManager")
        if budget is not None and not isinstance(budget,BudgetManager):
            raise TypeError("budget must be BudgetManager or None")
        if journal is not None and not isinstance(journal,CycleJournalBridge):
            raise TypeError("journal must be CycleJournalBridge or None")
        self.state=state;self.budget=budget;self.journal=journal
        self._journal_degraded=False

    @property
    def journal_degraded(self):
        return self._journal_degraded

    def initialize_checkpoint(self):
        if self.journal is None:
            return None
        if self._journal_degraded:
            raise RuntimeError("journal is degraded; kernel refuses further writes")
        return self.journal.checkpoint(self.state)

    def transition(self,target:CycleStatus,*,reason="",success_criteria_met=False,
                   verification_passed=False,expected_revision=None):
        if self._journal_degraded:
            raise RuntimeError("journal is degraded; kernel refuses further transitions")
        snap=self.state.snapshot()
        if expected_revision is not None and snap.revision!=expected_revision:
            raise RuntimeError("state revision conflict")
        # State first. A rejected transition leaves no journal intent behind, so
        # recovery can never mistake an unfulfilled intent for an applied fact.
        try:
            self.state.transition(target,reason=reason,success_criteria_met=success_criteria_met,
              verification_passed=verification_passed,expected_revision=snap.revision)
        except Exception:
            raise
        if self.journal is not None:
            try:
                self.journal.transition(self.state,target,reason=reason,
                  success_criteria_met=success_criteria_met,verification_passed=verification_passed)
                self.journal.checkpoint(self.state)
            except Exception as exc:
                # The state change is real; the journal now lags it. Mark degraded
                # and report committed-with-degraded-journal instead of pretending
                # the whole operation failed.
                self._journal_degraded=True
                return KernelTransitionReport(True,self.state.status,self.state.revision,False,
                    f"state transition committed; journal update failed and is degraded: {type(exc).__name__}")
        return KernelTransitionReport(True,self.state.status,self.state.revision,
            self.journal is not None,"transition committed")

    def budget_snapshot(self):
        return self.budget.snapshot() if self.budget is not None else None

    def audit_integrity(self, scheduler_snapshot):
        """Expose combined diagnostics without mutating state or scheduler."""
        from .cycle_integrity_audit import audit_cycle_integrity
        return audit_cycle_integrity(self.state.snapshot(), scheduler_snapshot)
