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


## CycleKernel transition integration (2026-12-01)

- CycleTaskFlow accepts an optional CycleKernel, requiring it to own the same CognitiveStateManager instance.
- When transitioning DELEGATING to EXECUTING for reserved assignments, the flow routes the lifecycle transition through the injected kernel; legacy direct-state behavior remains when no kernel is supplied.
- Added tests for the injected-kernel route and mismatched state-owner rejection.
- This wires lifecycle transition only: subsequent dispatch-record/start-receipt updates remain sequential state mutations outside a journaled atomic operation. Tests authored, not run locally.


## Incremental task registration fix (2026-12-01)

- Found that each add_tasks batch replaced state task_specs instead of preserving earlier batches, while scheduler retained them.
- TaskFlow now validates existing task_specs identity shape, rejects IDs duplicated across batches, and appends serialized specs instead of replacing the prior list.
- Added regression tests for two incremental batches (including dependency on an earlier task) and duplicate-ID refusal.
- Scheduler and state update are still sequential; optimistic revision conflict after scheduler mutation can leave a reconciliation case. Tests authored, not run locally.
