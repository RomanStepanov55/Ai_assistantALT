"""Independent journal/operation consistency verification.

The operations table records *what the runtime believes* about each mutation;
the append-only journal records *what happened, in order*. Recovery used to
trust the table alone, so a tampered or truncated table could present a
committed operation that no journal event ever completed. This module rebuilds
the expected marker sequence from the journal and compares it with the table.

It is read-only. It never commits, aborts, replays or repairs anything; it only
classifies. Every issue names the operation and the broken link so an operator
can decide.

Guarantee boundary: this verifies that internal bookkeeping is self-consistent.
It cannot prove that an external agent's effect occurred, and it never treats a
missing external effect as recoverable state.
"""
from __future__ import annotations

from dataclasses import dataclass

from .local_event_store import LocalEventStore

# Table state -> (required marker sequence from the table's own seq columns).
_MARKER_TYPES = {
    "operation_prepared": "prepared",
    "operation_applied": "applied",
    "operation_committed": "committed",
    "operation_aborted": "aborted",
}
_KNOWN_STATES = {"PREPARED", "APPLIED", "COMMITTED", "ABORTED"}
_REQUIRED = {
    "PREPARED": ("prepared",),
    "APPLIED": ("prepared", "applied"),
    "COMMITTED": ("prepared", "applied", "committed"),
    "ABORTED": ("prepared", "aborted"),
}
_SEQ_FIELD = {"prepared": "prepare_seq", "applied": "applied_seq",
              "committed": "commit_seq", "aborted": "commit_seq"}


@dataclass(frozen=True)
class JournalIssue:
    code: str
    op_id: str
    detail: str


@dataclass(frozen=True)
class JournalIntegrityReport:
    consistent: bool
    operations_checked: int
    events_checked: int
    issues: tuple
    orphan_markers: tuple

    @property
    def codes(self) -> tuple:
        return tuple(issue.code for issue in self.issues)


def _envelope_issues(events: list) -> list:
    """Validate result-commit envelopes independently of the operations table.

    A task may legitimately be prepared again after an aborted attempt (the
    runtime supports a retry with a new operation). What must never happen is a
    second prepare while one is still open, a terminal marker with no open
    prepare, or a second successful commit for the same task.
    """
    issues = []
    active = {}
    committed = set()
    for event in events:
        kind = event.get("event_type")
        payload = event.get("payload")
        if kind not in {"result_commit_prepared", "result_commit_committed",
                        "result_commit_aborted"}:
            continue
        if (not isinstance(payload, dict)
                or not isinstance(payload.get("task_id"), str)
                or not payload["task_id"].strip()):
            issues.append(JournalIssue("MALFORMED_COMMIT_EVENT", "", "commit event has invalid payload"))
            continue
        task_id = payload["task_id"]
        if kind == "result_commit_prepared":
            if task_id in active:
                issues.append(JournalIssue(
                    "DUPLICATE_PREPARE", task_id, "task has repeated prepare event"))
            elif task_id in committed:
                issues.append(JournalIssue(
                    "DUPLICATE_PREPARE", task_id,
                    "task was already committed and cannot be prepared again"))
            else:
                active[task_id] = event["seq"]
        elif task_id not in active:
            issues.append(JournalIssue(
                "TERMINAL_WITHOUT_PREPARE", task_id,
                "terminal marker has no matching prepare"))
        else:
            del active[task_id]
            if kind == "result_commit_committed":
                committed.add(task_id)
    for task_id in sorted(active):
        issues.append(JournalIssue(
            "PREPARED_WITHOUT_TERMINAL", task_id,
            "commit intent has no committed or aborted marker"))
    return issues


def verify_operation_journal(store: LocalEventStore, *, cycle_id: str) -> JournalIntegrityReport:
    """Rebuild expected marker positions and compare them with the operations table."""
    if not isinstance(store, LocalEventStore):
        raise TypeError("store must be LocalEventStore")
    if not isinstance(cycle_id, str) or not cycle_id.strip():
        raise ValueError("cycle_id must be non-empty")
    try:
        store.verify()
        events = store.events(cycle_id=cycle_id)
        operations = store.operations(cycle_id=cycle_id)
    except Exception as exc:
        return JournalIntegrityReport(
            False, 0, 0,
            (JournalIssue("JOURNAL_UNAVAILABLE", "",
                          f"journal or operation log is unreadable: {type(exc).__name__}"),),
            ())

    issues = []
    by_seq = {}
    markers = {}
    orphan_markers = []
    for event in events:
        seq = event.get("seq")
        by_seq[seq] = event
        kind = event.get("event_type")
        role = _MARKER_TYPES.get(kind)
        if role is None:
            continue
        payload = event.get("payload")
        op_id = payload.get("op_id") if isinstance(payload, dict) else None
        if not isinstance(op_id, str) or not op_id.strip():
            issues.append(JournalIssue("MALFORMED_MARKER", "", f"{kind} at seq {seq} has no op_id"))
            continue
        markers.setdefault((role, op_id), []).append(seq)

    known = {op["op_id"]: op for op in operations}
    for (role, op_id), seqs in sorted(markers.items(), key=lambda item: (item[0][1], item[0][0])):
        if op_id not in known:
            orphan_markers.append((role, op_id, tuple(seqs)))
            issues.append(JournalIssue(
                "ORPHAN_MARKER", op_id,
                f"journal has a {role} marker but no operation row"))
        if len(seqs) > 1:
            issues.append(JournalIssue(
                "DUPLICATE_MARKER", op_id,
                f"journal has {len(seqs)} {role} markers for one operation"))

    for op_id in sorted(known):
        op = known[op_id]
        state = op.get("state")
        if state not in _KNOWN_STATES:
            issues.append(JournalIssue("UNKNOWN_STATE", op_id,
                                       f"operation state is {state!r}"))
            continue
        for role in _REQUIRED[state]:
            seqs = markers.get((role, op_id), [])
            if not seqs:
                issues.append(JournalIssue(
                    "MISSING_MARKER", op_id,
                    f"operation is {state} but the journal has no {role} marker"))
                continue
            recorded = op.get(_SEQ_FIELD[role])
            if recorded not in seqs:
                issues.append(JournalIssue(
                    "MARKER_SEQ_MISMATCH", op_id,
                    f"operation records {_SEQ_FIELD[role]}={recorded} but the {role} "
                    f"marker is at {sorted(seqs)}"))
        # A row must not lag behind markers that already exist for it.
        if state == "PREPARED":
            for role in ("applied", "committed", "aborted"):
                if (role, op_id) in markers:
                    issues.append(JournalIssue(
                        "ROW_BEHIND_JOURNAL", op_id,
                        f"journal has a {role} marker but the row is still PREPARED"))
        elif state == "APPLIED":
            for role in ("committed", "aborted"):
                if (role, op_id) in markers:
                    issues.append(JournalIssue(
                        "ROW_BEHIND_JOURNAL", op_id,
                        f"journal has a {role} marker but the row is still APPLIED"))
        if state == "COMMITTED" and ("aborted", op_id) in markers:
            issues.append(JournalIssue(
                "CONTRADICTORY_MARKERS", op_id,
                "row is COMMITTED but the journal records an abort"))
        if state == "ABORTED" and ("committed", op_id) in markers:
            issues.append(JournalIssue(
                "CONTRADICTORY_MARKERS", op_id,
                "row is ABORTED but the journal records a commit"))
        prepare_seq = op.get("prepare_seq")
        applied_seq = op.get("applied_seq")
        commit_seq = op.get("commit_seq")
        if isinstance(prepare_seq, int) and isinstance(applied_seq, int) and applied_seq <= prepare_seq:
            issues.append(JournalIssue(
                "IMPLAUSIBLE_SEQUENCE", op_id, "applied_seq is not after prepare_seq"))
        if (isinstance(applied_seq, int) and isinstance(commit_seq, int)
                and commit_seq <= applied_seq and state == "COMMITTED"):
            issues.append(JournalIssue(
                "IMPLAUSIBLE_SEQUENCE", op_id, "commit_seq is not after applied_seq"))
        if isinstance(prepare_seq, int) and prepare_seq not in by_seq:
            issues.append(JournalIssue(
                "DANGLING_SEQUENCE", op_id,
                f"prepare_seq {prepare_seq} does not exist in the journal"))
        for field in ("applied_seq", "commit_seq"):
            value = op.get(field)
            if isinstance(value, int) and value not in by_seq:
                issues.append(JournalIssue(
                    "DANGLING_SEQUENCE", op_id,
                    f"{field} {value} does not exist in the journal"))

    issues.extend(_envelope_issues(events))
    return JournalIntegrityReport(
        not issues, len(operations), len(events), tuple(issues), tuple(orphan_markers))
