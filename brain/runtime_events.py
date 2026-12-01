"""Journal event types that carry operation bookkeeping rather than state deltas.

Both recovery and reconciliation must inspect these events, never replay them as
facts. Keeping the set in one module prevents the two read paths from drifting.
"""

ENVELOPE_EVENTS = frozenset({
    "operation_prepared", "operation_applied", "operation_committed", "operation_aborted",
    "result_commit_prepared", "result_commit_committed", "result_commit_aborted",
})
