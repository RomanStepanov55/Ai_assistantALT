# CognitiveStateManager foundation — 2026-11-30

Adds a standalone state owner for the ACA cycle contract.

- Owns the lifecycle controller and checkpoint state.
- Returns defensive checkpoint snapshots.
- Supports optimistic revision checks for writes.
- Validates step/evidence ID changes through the checkpoint contract.
- Keeps this component isolated from the legacy runtime pending integration review.

Tests are added but have not been executed in this environment.
