import pytest
from brain.cycle_kernel import CycleKernel
from brain.contracts import CycleStatus
from brain.cognitive_state_manager import CognitiveStateManager
from brain.local_event_store import LocalEventStore
from brain.cycle_journal_bridge import CycleJournalBridge
from brain.budget_manager import BudgetManager, BudgetLimits


def test_kernel_transition_checkpoints(tmp_path):
    store=LocalEventStore(str(tmp_path/"events.db"))
    state=CognitiveStateManager.create("cycle","goal")
    kernel=CycleKernel(state,journal=CycleJournalBridge(store),budget=BudgetManager(BudgetLimits()))
    kernel.initialize_checkpoint()
    report=kernel.transition(CycleStatus.UNDERSTANDING)
    assert report.transitioned and report.journaled
    recovered=store.load_checkpoint("cycle")
    assert recovered["payload"]["status"]=="UNDERSTANDING"
    store.close()


def test_kernel_rejects_transition_without_journal_intent(tmp_path):
    store=LocalEventStore(str(tmp_path/"events.db"))
    state=CognitiveStateManager.create("cycle","goal")
    kernel=CycleKernel(state,journal=CycleJournalBridge(store))
    kernel.initialize_checkpoint()
    with pytest.raises(Exception):
        kernel.transition(CycleStatus.REASONING) # illegal skip
    # A rejected transition must leave no intent that recovery could misread.
    assert not kernel.journal_degraded
    assert state.status==CycleStatus.CREATED
    assert not [e for e in store.events(cycle_id="cycle")
                if e["event_type"]=="lifecycle_transition"]
    kernel.transition(CycleStatus.UNDERSTANDING)
    assert state.status==CycleStatus.UNDERSTANDING
    store.close()


def test_kernel_without_journal():
    state=CognitiveStateManager.create("cycle","goal")
    kernel=CycleKernel(state)
    report=kernel.transition(CycleStatus.UNDERSTANDING)
    assert report.transitioned and not report.journaled
