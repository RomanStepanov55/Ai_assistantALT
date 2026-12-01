"""Tests for read-only integrated recovery audit."""
from types import SimpleNamespace
from brain.recovery_audit import audit_recovery_path


class FakeStore:
    def verify(self): return True
    def load_checkpoint(self, cycle_id): return None
    def events(self, **kwargs): return []


class FakeManager:
    def recover(self, store, cycle_id):
        return {"checkpoint": None, "needs_reconciliation": False}


def clean_state():
    return SimpleNamespace(checkpoint=SimpleNamespace(state={
        "task_specs": [], "dispatches": [], "agent_results": []
    }))


def test_recovery_audit_blocks_without_checkpoint_candidate():
    report=audit_recovery_path(clean_state(), {}, FakeStore(), cycle_id="c1")
    assert not report.ready_for_operator_review
    assert report.recommendation=="STOP_AND_HUMAN_REVIEW"
    assert any(code=="RECOVERY_CANDIDATE_FAILED" for code,_ in report.blockers)


def test_integrated_audit_clean_candidate_and_inputs_unchanged():
    state=clean_state()
    sched={}
    report=audit_recovery_path(state,sched,FakeStore(),cycle_id="c1",
                               recovery_manager=FakeManager())
    assert report.ready_for_operator_review
    assert report.recommendation=="REVIEW_CLEAR_AUDIT_BEFORE_ANY_RESUME"
    assert state.checkpoint.state["agent_results"]==[]
    assert sched=={}
