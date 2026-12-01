# Result ingestion journal protocol (2026-12-01)

Ingestion optionally accepts a CycleJournalBridge. When supplied, it appends a small `result_commit_prepared` intent event before mutating state/scheduler, then `result_commit_committed` after both in-memory side effects succeed. If scheduler finishing fails, the receipt compensation is attempted and an `result_commit_aborted` marker is best-effort.

If prepare append fails, ingestion raises before state/scheduler mutation. If the post-commit journal marker fails, the report explicitly indicates that state and scheduler committed but journal confirmation is missing; reconciliation is required.

This is a journaled protocol, **not an atomic transaction**. There is still a crash window between writes, no automatic recovery of these events, and the optional bridge is not mandatory. Events intentionally carry identifiers and outcome metadata, not full agent content. Tests authored, not run locally.
