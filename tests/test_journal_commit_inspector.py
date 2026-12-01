from brain.local_event_store import LocalEventStore
from brain.journal_commit_inspector import inspect_journal_result_commits

def test_pending_prepared_detected(tmp_path):
    store=LocalEventStore(str(tmp_path/"journal.sqlite"))
    store.append("c","result_commit_prepared",{"task_id":"t","agent_id":"a"})
    report=inspect_journal_result_commits(store,cycle_id="c")
    assert report.pending==("t",)
    assert report.issues[0].code=="PREPARED_WITHOUT_TERMINAL"
    store.close()

def test_terminal_marker_clears_pending(tmp_path):
    store=LocalEventStore(str(tmp_path/"journal.sqlite"))
    store.append("c","result_commit_prepared",{"task_id":"t","agent_id":"a"})
    store.append("c","result_commit_committed",{"task_id":"t","scheduler_status":"SUCCEEDED"})
    report=inspect_journal_result_commits(store,cycle_id="c")
    assert report.consistent and not report.pending and not report.issues
    store.close()

def test_terminal_without_prepare_detected(tmp_path):
    store=LocalEventStore(str(tmp_path/"journal.sqlite"))
    store.append("c","result_commit_aborted",{"task_id":"t"})
    report=inspect_journal_result_commits(store,cycle_id="c")
    assert report.issues[0].code=="TERMINAL_WITHOUT_PREPARE"
    store.close()
