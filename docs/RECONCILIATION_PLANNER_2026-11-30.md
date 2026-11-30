# Reconciliation Planner

Pure read-only planning layer over cycle consistency diagnostics. Maps detected
issues to conservative action labels (stop/inspect or quarantine) with explicit
human-review requirement and rationale.

No state or scheduler mutation, no automatic retry, no inferred execution
outcome, no external action, and no data deletion. Unknown issue codes default
to STOP_AND_INSPECT. The plan is advisory, not a recovery command.

Tests authored; not run in this environment.
