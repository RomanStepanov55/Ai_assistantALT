"""Read-only scanner for journaled result-commit sequences.

It detects PREPARED intents without terminal markers and malformed/duplicate
terminal markers. It does not repair, retry, or execute work.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class CommitSequenceIssue:
    task_id: str
    code: str
    detail: str
    action: str = "STOP_AND_REVIEW"

@dataclass(frozen=True)
class CommitSequenceReport:
    consistent: bool
    pending: tuple
    issues: tuple


def inspect_journal_result_commits(store, *, cycle_id: str):
    if not isinstance(cycle_id,str) or not cycle_id.strip():
        raise ValueError("cycle_id must be non-empty")
    store.verify()
    events=store.events(cycle_id=cycle_id)
    active={}
    issues=[]
    terminal=set()
    for ev in events:
        kind=ev.get("event_type")
        payload=ev.get("payload")
        if kind not in {"result_commit_prepared","result_commit_committed","result_commit_aborted"}:
            continue
        if not isinstance(payload,dict) or not isinstance(payload.get("task_id"),str) or not payload["task_id"].strip():
            issues.append(CommitSequenceIssue("", "MALFORMED_COMMIT_EVENT", "commit event has invalid payload"))
            continue
        task=payload["task_id"]
        if kind=="result_commit_prepared":
            if task in active or task in terminal:
                issues.append(CommitSequenceIssue(task,"DUPLICATE_PREPARE","task has repeated prepare event"))
            else:
                active[task]=payload
        else:
            if task not in active:
                issues.append(CommitSequenceIssue(task,"TERMINAL_WITHOUT_PREPARE","terminal marker has no matching prepare"))
                continue
            if task in terminal:
                issues.append(CommitSequenceIssue(task,"DUPLICATE_TERMINAL","multiple terminal markers for one prepared task"))
                continue
            terminal.add(task)
            del active[task]
    pending=tuple(sorted(active))
    for task in pending:
        issues.append(CommitSequenceIssue(task,"PREPARED_WITHOUT_TERMINAL","commit intent has no committed or aborted marker"))
    return CommitSequenceReport(not issues,pending,tuple(issues))
