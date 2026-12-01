# Cycle Task Flow

Connects TaskSpec registration during PLANNING, capability-based readiness,
state-aware reservation during DELEGATING, and explicit scheduler start.

- No executor is called. RUNNING indicates an assignment is started and awaits external work.
- State and scheduler writes remain sequential; compensation/transactional guarantees are not claimed.
- Capability readiness is derived from enabled agents when not explicitly supplied.
- Tests authored, not run.


## Start-state synchronization audit (2026-12-01)

- When scheduler assignments transition to RUNNING, CycleTaskFlow now synchronizes matching dispatch records to RUNNING and merges assignment IDs into the start receipt list using an optimistic state revision.
- Refuses malformed dispatch/start receipt state and unmatched assignment IDs. The scheduler/state sequence remains non-transactional; partial scheduler starts can still require integrity review.
- Added regression assertions for dispatch status and start receipt. Tests authored, not run locally.
