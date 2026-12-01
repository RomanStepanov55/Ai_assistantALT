# ACA 2.0 multi-wave DAG execution (2026-12-01)

Status: implemented on branch `aca2-runtime`, based on `origin/brain-v2` at
`e5645de`. This cycle closes the known defect O1 from
`docs/ACA2_RELIABILITY_LAB_2026-12-01.md`: a task that depends on another task
could never run in the same cycle, because dispatch was legal only while the
cycle was `DELEGATING` and the first start moves it to `EXECUTING`.

The work extends the existing `CycleRuntime`, `AgentScheduler`,
`CycleTaskFlow` and `runtime_invariants` instead of adding a competing runtime.
It does not change `main`, does not execute agent code or models, and does not
add a network or external-process dependency.

## Claim status

| Claim | Evidence label |
| --- | --- |
| A three-wave DAG (`A+B -> C(dep A)+D(dep B) -> E(dep C,D)`) runs to completion in one cycle | **proven by test**: `tests/test_runtime_three_wave.py`, injected deterministic workers |
| A dependent task is never reserved before every dependency succeeded | **proven by test**: `test_runtime_multi_wave.py`, `test_runtime_wave_faults.py` |
| Missing, duplicate, cyclic and failed dependencies are refused, never silently dropped | **proven by test**: `tests/test_task_orchestrator.py`, `test_runtime_multi_wave.py` |
| Failure propagation blocks all downstream tasks transitively | **proven by test**: scheduler unit test plus three-wave failure scenario |
| Reservation order is deterministic (priority descending, then task ID) | **proven by test**: `test_multiple_ready_tasks_are_ordered_by_priority_then_id` |
| Budget is enforced across waves and refunded on cancellation | **proven by test**: `test_budget_is_enforced_across_waves`, cancellation tests |
| An unstarted reservation can be cancelled and refunded; a started one cannot | **proven by test**: `test_a_started_task_cannot_be_cancelled` |
| Durable reconciliation classifies every operation and proposes only bookkeeping candidates | **proven by test**: `tests/test_runtime_reconciliation.py` (14 cases) |
| Recovery never re-executes external work and never invents a receipt | **proven by test**: three-wave recovery cases, wave-fault cases, model sequences (invocation-counted workers) |
| Faults at wave discovery / reservation / start / ingestion / scheduler completion / checkpoint write / commit marker / recovery leave safe, classified states | **simulated**: in-process monkeypatched exceptions |
| A real process crash or power loss was survived | **not tested**: no SIGKILL/power-loss harness; only exception paths are exercised |
| Multi-process or distributed atomicity | **not tested / out of scope** (unchanged O2/O6) |
| Recovery reconstructs evidence written after the last checkpoint | **not tested**: evidence remains in-memory between checkpoints (unchanged O3) |

Commands and results are recorded at the end of this document.

## Wave contract

The contract is explicit and shared by `brain/cycle_waves.py`,
`brain/cycle_dispatch.py`, `brain/cycle_runtime.py` and
`brain/cycle_task_flow.py`.

1. **Dispatch window.** A reservation is legal only in `DELEGATING` (wave 1) or
   `EXECUTING` (later waves). Every other phase refuses without mutation. Raw
   lifecycle transitions are still forbidden for `VERIFYING`, `REFLECTING` and
   `COMPLETED`.
2. **Wave discovery.** `CycleRuntime.next_wave()` calls
   `plan_next_wave(state, scheduler)`, which is read-only. It reports:
   `dispatchable`, `wave_index`, `ready_task_ids`, `active_task_ids`,
   `blocked_task_ids`, `failed_task_ids`, `succeeded_task_ids`,
   `queued_task_ids`, `wave_labels` and a human `reason`.
3. **Ready selection.** A task is ready when it is `QUEUED` and *all* of its
   dependencies are `SUCCEEDED`. Capability routing is applied later by the
   dispatcher, so the planner never hides a structurally ready task. Ordering is
   `(-priority, task_id)`.
4. **In-flight barrier.** If any task is `ASSIGNED` or `RUNNING`, the planner
   returns `dispatchable=False`. A later wave is only planned after the previous
   wave is fully resolved, so a task is never reserved while an earlier
   reservation could still fail and block it. This is what makes wave discovery
   reproducible.
5. **Reservation.** `dispatch_wave()` reserves each ready task through
   `dispatch_task()`, one durable operation per task (`op_prefix-task`). If one
   reservation fails, the wave stops; already-committed reservations stay
   committed and the failure is reported in `WaveDispatchReport.failed`.
   Compensation `release()` returns an untouched reservation to `QUEUED` and
   refunds its budget, so the same task can be retried; it is deliberately not a
   cancellation and does not block dependents.
6. **Start.** `start_wave()` starts every `ASSIGNED` task in sorted task order.
   The first start performs the `DELEGATING -> EXECUTING` transition; later
   starts are state-idempotent. A failed start stops the batch and leaves the
   remaining reservations `ASSIGNED` for a retry.
7. **Ingestion.** Results are ingested as before: only `EXECUTING`, only a
   started assignment, identity-checked against both owners. A success makes
   dependents ready; a failure cascades `BLOCKED` transitively.
8. **Wave completion / next-wave readiness.** A wave is complete when no task is
   `ASSIGNED`/`RUNNING` and every dispatched result was ingested. `next_wave()`
   then exposes the next dependency layer or explains why none exists
   ("in flight", "failure propagation", "all terminal", "no tasks").
9. **Budget.** Each reservation checks and consumes `steps=1, calls=1` in the
   shared `BudgetManager`. A rejected reservation consumes nothing. Cancelling
   an untouched reservation refunds exactly those units. A started task is never
   refunded: its external effect may exist.
10. **Failure propagation.** A failed, blocked or cancelled dependency blocks
    all downstream tasks transitively (fixpoint, order-independent). No caller
    may remove or satisfy a dependency to make a task runnable.
11. **Cancellation.** `cancel_task()` cancels a `QUEUED` task or an untouched
    `ASSIGNED` reservation, blocks its dependents, and records the status in
    cycle state. `RUNNING` tasks cannot be cancelled and must be resolved with a
    result. Cancellation is an explicit operator decision: it blocks dependents
    but is *not* itself a failure, so a cycle may complete when every remaining
    criterion is satisfied by the tasks that did run. Completion still refuses
    while any task is `FAILED` or `BLOCKED`.
12. **Completion eligibility.** Unchanged gates apply after the last wave:
    execution barrier (no non-terminal task), criteria reflection, schema-checked
    verification summary, then `complete_cycle`. A failed middle wave therefore
    ends in `REFLECTING` with an explicit refusal, never in a false `COMPLETED`.

`wave_index` is the DAG depth of the ready layer (one plus the maximum depth of
its dependencies), not a count of dispatches. After a failure that removes an
earlier layer, a later ready layer keeps its depth label; the barrier and
readiness rules, not the label, decide what may run.

## Dependency semantics

| Case | Behaviour |
| --- | --- |
| no dependencies | ready in wave 1 |
| missing dependency ID | `TaskSpec` accepts it, but registration/restore rejects it (`SchedulerError`) and no owner is mutated |
| duplicate dependency entry | `TaskSpec.__post_init__` raises `ValueError("dependencies must not repeat")` |
| dependency cycle | `AgentScheduler.add_tasks` rejects it before mutation |
| self-dependency | rejected by `TaskSpec` |
| failed / blocked / cancelled dependency | dependents become `BLOCKED` transitively |
| never-terminal dependency | dependents stay `QUEUED`; the planner never declares a wave |
| several ready tasks | dispatched in `(-priority, task_id)` order |

`restore_from_snapshot` now derives transitive blocking from dependency statuses
instead of demanding a state record that the state schema never stores for
blocked tasks. It also validates that queued tasks do not sit behind a failure
and that blocked tasks trace to a failed dependency. Snapshot validation is
atomic: a refused snapshot leaves the scheduler unchanged.

## Journal / checkpoint reconciliation

`brain/runtime_reconciliation.py` adds a bounded, read-only reconciliation and
`CycleRuntime.reconcile()` exposes it. Recovery calls it and merges its issues
into `RuntimeRecoveryReport.reasons`.

Areas compared: `checkpoint`, `state` (when live owners are supplied),
`snapshot` (runtime schema validator), `budget`, `evidence`, `lifecycle`,
`scheduler`, `journal`, `operations`, `tail`.

Operation classification:

| Operation state | Action | Rule |
| --- | --- | --- |
| `COMMITTED` | `IGNORE` (or `MANUAL_REVIEW` when newer than the checkpoint) | already durable |
| `ABORTED` | `IGNORE` | no effect was applied |
| `APPLIED` and durably snapshotted (`applied_seq <= anchor`, revision `<=` checkpoint revision, no `needs_reconciliation`) | `FINALIZE` | committing the marker changes no owner |
| `APPLIED` but not durably snapshotted | `MANUAL_REVIEW` | must never be replayed |
| `PREPARED` | `MANUAL_REVIEW` | intent without a proven effect; never replay blindly |
| unknown state | `MANUAL_REVIEW` | explicit refusal |

A report is `safe` only when no area is `DIVERGED`/`UNAVAILABLE` and no candidate
needs manual review. `PENDING` finalization alone is safe because it authorizes
bookkeeping only. Reconciliation never commits, aborts, retries, executes or
replays anything; the tests assert the checkpoint, journal length, operation
rows and scheduler snapshot are byte-identical before and after a call.

Recovery still finalizes durable `APPLIED` operations itself. If that
finalization write fails, the operation stays `APPLIED`, is reported in
`incomplete_operations`, and `needs_reconciliation` stays `True`.

## Fault injection

| Injected fault | Where | Observed result |
| --- | --- | --- |
| wave discovery raises | `runtime.next_wave` | exception propagates; no owner, journal or operation changes |
| dependency graph raises | `scheduler.dependency_waves` | exception propagates; nothing mutates |
| reservation fails mid-wave | `runtime.dispatch_task` for the second task | first reservation committed, wave stops, `failed` names the task; retry after the barrier is safe |
| start fails mid-wave | `runtime.start_assignment` for the second task | first task `RUNNING`, second stays `ASSIGNED`; retry starts only the pending one |
| cycle-state write fails during reservation | `state.update_state` | operation `ABORTED`, reservation released, budget refunded, task `QUEUED`, retry succeeds |
| ingestion mutation raises | `ingest_agent_result` | operation `ABORTED`; owner snapshot byte-identical; task stays `RUNNING` |
| scheduler completion raises | `scheduler.finish` | ingestion reports `accepted=False`, receipt compensated, task `RUNNING`, retry accepted |
| checkpoint persistence fails at reservation | `store.save_runtime_checkpoint` | operation `APPLIED`; live owners moved, durable checkpoint did not; recovery requires reconciliation and rebuilds the task as `QUEUED` without running it |
| commit marker fails at reservation | `store.commit_operation` | operation `APPLIED` with a durable snapshot; recovery finalizes it, restores the same assignment and consumes no extra budget |
| finalization write fails during recovery | `store.commit_operation` in recovery | operation stays `APPLIED`, reported incomplete, `needs_reconciliation=True` |
| journal `verify()` fails | `store.verify` | recovery refuses speculation (`restored=False`) and mutates nothing |
| operation log unreadable | `store.operations` | recovery restores from the durable snapshot, reports the failure, runs nothing |

Every fault above is a **simulated exception** inside one component. A real
process crash (SIGKILL/power loss) is not reproduced; durability arguments rely
on the SQLite checkpoint and operation table ordering, not on a crash test.

## Tests added or extended

| File | Content |
| --- | --- |
| `tests/test_runtime_multi_wave.py` | 11 tests: wave layering, three-wave flow, barrier, failure propagation, cancellation + refund, independent-cancel completion, never-terminal dependency, deterministic order, cross-wave budget, duplicate/missing dependency registration |
| `tests/test_runtime_three_wave.py` | 4 tests: injected-worker three-wave success, commit-crash recovery without re-run, failed middle wave (blocked final wave, refused completion), checkpoint-persistence crash requiring reconciliation |
| `tests/test_runtime_reconciliation.py` | 14 tests: healthy cycle, per-wave safety, PREPARED / APPLIED-beyond-anchor / durable-APPLIED, journal tail, state drift, scheduler drift, budget overflow, missing evidence, false completion, unreadable journal, argument validation, missing checkpoint |
| `tests/test_runtime_wave_faults.py` | 14 tests: the fault matrix above plus release/retry and dependency refusal |
| `tests/test_runtime_model_sequences.py` | 20 new seeded multi-wave sequences over the five-task DAG with invariant + reconciliation audit after every action, optional illegal probe, deterministic failure and cancellation branches, shrink-to-minimal-prefix retention |
| `tests/test_cycle_dispatch.py` | replaced the old DELEGATING-only assertion with explicit new-contract tests (EXECUTING allowed, pre-delegating rejected, post-execution rejected, dependent not reserved early) |
| `tests/test_cycle_task_flow.py` | dispatch_ready in EXECUTING for a later wave, and rejected outside the execution window |
| `tests/test_task_orchestrator.py` | unchanged; still covers failed-dependency blocking, cycles, duplicate IDs and slot limits |

No existing test was deleted or weakened. The two tests that encoded the old
DELEGATING-only restriction now assert the new contract explicitly.

## Files changed

- `brain/cycle_waves.py` (new) — `WaveReport`, `plan_next_wave`.
- `brain/runtime_reconciliation.py` (new) — area verdicts, operation candidates,
  `reconcile`.
- `brain/runtime_events.py` (new) — shared `ENVELOPE_EVENTS` (moved out of
  `cycle_runtime`; the name stays importable there).
- `brain/cycle_runtime.py` — EXECUTING dispatch window, `next_wave`,
  `dispatch_wave`, `start_wave`, `cancel_task`, `reconcile`, recovery
  reconciliation merge, wrapped commit-marker failure, dependency validation in
  `_validate_snapshot`.
- `brain/cycle_dispatch.py` — dispatch phases constant, release-based
  compensation.
- `brain/cycle_task_flow.py` — `dispatch_ready` in the execution window.
- `brain/task_orchestrator.py` — duplicate-dependency rejection, transitive
  `_refresh_blocked`, `dependency_ready`, `dependency_waves`, `release`, stricter
  atomic `restore_from_snapshot`.
- `brain/runtime_invariants.py` — dependency identity/cycle checks and
  satisfaction/blocked/queued invariants.
- Tests listed above.

## Verification (executed)

```
python -m pytest tests/test_runtime_multi_wave.py tests/test_runtime_three_wave.py \
  tests/test_runtime_reconciliation.py tests/test_runtime_wave_faults.py \
  tests/test_runtime_model_sequences.py tests/test_runtime_recovery_stress.py \
  tests/test_runtime_invariants.py tests/test_cycle_dispatch.py \
  tests/test_cycle_task_flow.py tests/test_task_orchestrator.py -q
-> 131 passed in 13.89s

python -m pytest tests -q
-> 633 passed in 35.97s
```

The full-suite number is the one produced by the last run before this document
was committed; see the ledger entry for the commit hash.

## Open limitations

- **O2 / O6 (unchanged):** no distributed atomicity and no multi-process runtime
  test; SQLite remains the only durable authority and owners are in-memory.
- **O3 (unchanged):** evidence lives in memory between checkpoints.
- **O4 (partially addressed):** `CycleRuntime.reconcile()` produces a read-only
  report with finalization candidates, but there is still no mutating operator
  command that applies a candidate; recovery remains the only writer.
- **O5 (unchanged):** recovery validates the checksummed checkpoint against the
  runtime schema and journal anchors, not against a full independent replay.
- **O7 (unchanged):** budget accounting is caller-reported; execution-time token
  usage is not measured.
- **O8 (unchanged):** all new faults are in-process simulated exceptions; no
  SIGKILL, power-loss or disk-full test exists.
- A cancelled task is not counted as "unresolved" by `complete_cycle`; it only
  refuses `FAILED`/`BLOCKED`. This is intentional (cancellation is operator
  intent) and is now pinned by `test_cancelling_an_independent_task_leaves_completion_eligible`,
  but it means criteria must not reference a cancelled task if completion is
  expected.
