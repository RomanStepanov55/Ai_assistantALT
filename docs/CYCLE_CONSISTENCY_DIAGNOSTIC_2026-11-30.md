# Cycle Consistency Diagnostic

Read-only diagnostic comparing task specifications, dispatch records, scheduler
snapshots, and ingested result task IDs.

It reports structural mismatches and duplicate records; it does not repair,
mutate, replay, or infer truth. This is intentionally a diagnostic seam before
transactional reconciliation work. Tests authored, not executed.
