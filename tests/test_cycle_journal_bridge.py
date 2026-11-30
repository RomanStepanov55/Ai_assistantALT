import pytest
from brain.contracts import CycleStatus
from brain.cognitive_state_manager import CognitiveStateManager
from brain.local_event_store import LocalEventStore
from brain.cycle_journal_bridge import CycleJournalBridge
from brain.recovery_manager import RecoveryManager


def test_bridge_records_state_and_transitions_for_replay(tmp_path):
    store=LocalEventStore(str(tmp_path/"journal.db")); bridge=CycleJournalBridge(store)
    state=CognitiveStateManager.create("c","goal")
    bridge.checkpoint(state)
    for target in (CycleStatus.UNDERSTANDING,CycleStatus.REASONING):
        bridge.transition(state,target)
        state.transition(target)
    patch={"memo":"value"}
    bridge.state_patch(state,patch);state.update_state(patch)
    result=RecoveryManager().recover(store,"c")
    assert result["checkpoint"].status==CycleStatus.REASONING
    assert result["checkpoint"].state["memo"]=="value"
    assert result["replayed_events"]==3
    store.close()


def test_bridge_checkpoint_anchor(tmp_path):
    store=LocalEventStore(str(tmp_path/"journal.db"));bridge=CycleJournalBridge(store)
    state=CognitiveStateManager.create("c","goal")
    bridge.checkpoint(state)
    assert store.load_checkpoint("c")["payload"]["goal"]=="goal"
    store.close()
