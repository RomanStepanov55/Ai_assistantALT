# Cycle Consistency Diagnostic

Read-only diagnostic comparing task specifications, dispatch records, scheduler
snapshots, and ingested result task IDs/status.

The diagnostic detects orphaned dispatch/result records, duplicate records,
malformed snapshots, assignment/agent mismatches, terminal status divergence,
and ingested results paired with a still-active scheduler task. Status lag
between ASSIGNED and RUNNING is tolerated as an expected active-boundary lag.

It does not repair, mutate, replay, or infer truth. Tests are authored, not
executed in this environment.
