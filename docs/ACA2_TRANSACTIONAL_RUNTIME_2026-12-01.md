# ACA 2.0 transactional cycle runtime (2026-12-01)

Status: implemented on branch `aca2-runtime` (based on `origin/brain-v2`).
This document describes the runtime boundary, the operation protocol, recovery
semantics, the failure matrix, and the exact verification evidence. It is not a
claim of distributed atomicity: SQLite is the only durable store and all
in-memory owners are reconstructible local bookkeeping.

## Scope and ownership

`brain/cycle_runtime.py` composes the existing ACA 2.0 owners. It does not take
ownership of their state.

| Owner | Authoritative for | Runtime contract |
| --- | --- | --- |
| `CognitiveStateManager` | lifecycle status, cycle state, revision | mutated inside a prepared operation only |
| `AgentScheduler` | task DAG, assignments, slots | specialised by coordinator/agent registries; restorable from cycle state |
| `BudgetManager` | step/call/token counters | checked before mutation, refunded only after provable compensation |
| `EvidenceStore` | evidence records and provenance | snapshotted into the runtime checkpoint, never upgraded by the runtime |
| `EvidenceValidator` | claim reference/status validation | invoked by result ingestion only |
| `LocalEventStore` | journal, operations, checkpoints | sole durable authority for mutation records |
| `CycleJournalBridge` | cycle checkpoint payload | used only through the runtime |
| `RecoveryManager` | event replay of legacy state events | extended to classify operation envelopes |

The runtime is the only new component that writes the operation protocol. No
other module calls `prepare_operation`/`commit_operation`.

## Operation protocol

Every mutating use case is one operation with a caller-supplied `op_id`:

```
PREPARED ──apply──► APPLIED ──commit──► COMMITTED
    │                   │
    └────abort──────────┴──────────────► ABORTED
```

1. `prepare_operation(cycle_id, op_id, kind, request)` appends
   `operation_prepared` and inserts a durable `PREPARED` row in the same SQLite
   transaction. A retry with an identical request returns the existing record
   (`reused=True`) instead of appending a second intent. A different request
   with the same `op_id` raises `OperationConflict`. An `ABORTED` or
   `COMMITTED` operation cannot be silently reused for a new attempt.
2. The mutation runs against the owners.
3. `apply_operation(op_id, result)` appends `operation_applied` and stores the
   JSON result (including the state revision).
4. `_persist_snapshot()` writes the legacy cycle checkpoint and the runtime
   checkpoint (full state + revision + evidence snapshot + budget snapshot,
   anchored to the journal position, SHA-256 checksummed).
5. `commit_operation(op_id)` appends `operation_committed`.

A `RuntimeReport` marks `replayed=True` only when a COMMITTED operation was
returned from the journal without executing the mutation again.

### What the journal records

| Event | Meaning | Replayed as state? |
| --- | --- | --- |
| `operation_prepared` | durable intent only | no |
| `operation_applied` | every owner accepted the effect; snapshot pending/durable | no |
| `operation_committed` | effect and snapshot are durable | no |
| `operation_aborted` | prepared attempt that did not reach the owners | no |
| `lifecycle_transition` | state transition that already succeeded | yes (legacy replay) |
| `state_patch`, `steps_updated`, `evidence_ids_updated`, `budget_snapshot_updated` | legacy state deltas | yes |
| `result_commit_prepared/committed/aborted` | result-ingestion sub-transaction markers | classified only |

`RecoveryManager` treats envelope events as bookkeeping: it tracks open
operation IDs and reports them, but never applies them to state. An operation
that was never started has no durable record at all, which is distinct from a
`PREPARED` record that may or may not have reached an owner.

## Sequence diagram

```mermaid
sequenceDiagram
    participant Caller
    participant RT as CycleRuntime
    participant J as LocalEventStore
    participant S as CognitiveStateManager
    participant C as AgentScheduler
    participant E as EvidenceStore

    Caller->>RT: transition/register/dispatch/start/ingest(op_id)
    RT->>J: prepare_operation (PREPARED + event)
    alt replay of COMMITTED op
        J-->>RT: recorded result
        RT-->>Caller: RuntimeReport(replayed=True)
    else new op
        RT->>S: guarded mutation (revision checked)
        RT->>C: scheduler mutation (slots, dependencies, budget)
        RT->>E: evidence read/validate (never upgraded)
        RT->>J: apply_operation (APPLIED + result)
        RT->>J: checkpoint (state, revision, evidence, budget)
        alt persistence failed
            RT-->>Caller: RuntimeTransactionError (op stays APPLIED)
        else persistence ok
            RT->>J: commit_operation (COMMITTED + event)
            RT-->>Caller: RuntimeReport(replayed=False)
        end
    end
```

## Mutation consistency protocol

- **Guards before effects.** Lifecycle status, declared task identity,
  assignment identity, revision and budget are checked before any mutation.
- **Compensation is explicit and narrow.** Task registration removes only
  untouched queued tasks; dispatch cancels an `ASSIGNED` reservation and refunds
  the reservation budget only after the cancel succeeded. `start_assignment`
  cannot be undone, so a state-update failure raises `PartialEffectError` and
  the operation stays `APPLIED`.
- **Durability after acceptance.** The checkpoint is written after every owner
  accepted the change and before the commit marker.
- **No cross-store transaction claim.** The runtime does not claim atomicity
  across SQLite and in-memory owners. A crash between steps is surfaced as
  `APPLIED`/`PREPARED` and requires reconciliation.

## Recovery protocol

`CycleRuntime.recover()` is read-only with respect to external work. It:

1. verifies the full journal hash chain;
2. loads the runtime checkpoint and rejects a missing, mis-addressed,
   checksum-corrupt or identity-mismatched snapshot;
3. validates lifecycle status, revision, task-spec identity/uniqueness, dispatch
   identity/uniqueness/declaration, started-assignment provenance, result
   receipts (unique, dispatched), evidence references and budget snapshot;
4. reconstructs `CognitiveStateManager` at the recorded revision, and the
   evidence/budget snapshots when present;
5. classifies operations:

| Durable state | Recovery classification |
| --- | --- |
| `COMMITTED` | restored, no action |
| `ABORTED` | restored, terminal, no action |
| `PREPARED` | incomplete; reconciliation required; never replayed |
| `APPLIED`, `applied_seq <= checkpoint.journal_seq`, no integrity flag | effect already in the snapshot; finalize the commit marker |
| `APPLIED`, otherwise | incomplete; reconciliation required |
| unknown | reconciliation required |

6. reports journal state events written after the anchor as divergence
   (`journal advanced beyond the durable checkpoint`).

Recovery never starts a scheduler task, re-dispatches work, ingests a result or
retries external execution. `CycleRuntime.build_scheduler_from_state()` rebuilds
scheduler bookkeeping (`QUEUED`/`ASSIGNED`/`RUNNING`/terminal, assignment IDs,
slot bounds, assignment counter) from the declared cycle state; it performs no
lifecycle transition and starts nothing.

## Failure matrix

| Injected failure | Durable result | Journal state | Recovery outcome |
| --- | --- | --- | --- |
| mutation guard rejects (illegal transition, bad task, slot/budget) | unchanged | `operation_aborted` | clean, no reconciliation |
| owner mutation raises before effect | unchanged | `operation_aborted` | clean |
| state update fails after scheduler start | state stale, scheduler `RUNNING` | `APPLIED` + integrity flag | incomplete, reconciliation required |
| process dies after `apply` before checkpoint | last committed snapshot | `APPLIED` with `applied_seq > anchor` | incomplete, reconciliation required |
| process dies after checkpoint before commit marker | effect durable in snapshot | `APPLIED` with `applied_seq <= anchor` | commit marker finalized, clean |
| checkpoint persistence fails | last committed snapshot | `APPLIED` | incomplete, reconciliation required |
| journal tampered / chain broken | — | verify fails | refuses recovery |
| runtime checkpoint edited | — | checksum/identity fails | refuses recovery |
| duplicate task/dispatch/receipt or missing evidence in snapshot | — | — | reconciliation required |
| `result_ingestion` reports integrity review | partial state | `APPLIED` + `needs_reconciliation` | incomplete, not auto-committed |
| stray state event after checkpoint | — | divergence | reconciliation required |

## Test matrix

All commands run in the worktree on Windows, Python 3.13.1, pytest 9.2.0.

| Suite | Result |
| --- | --- |
| `python -m pytest tests -q` | **485 passed** in 20.93 s |
| `python -m pytest tests/test_cycle_runtime.py -q` | **18 passed** in 1.04 s |
| ACA2 runtime-adjacent suites (cycle kernel, journal, recovery, task flow, ingestion, scheduler, budget, evidence, verification, reflection, completion) | covered inside the 480 and passing |

`tests/test_cycle_runtime.py` contains:

- deterministic full cycle: create → understand → reason → plan → register →
  delegate → dispatch → start → ingest → verify → reflect → complete;
- replay of committed operations with no state revision or event growth;
- operation-ID conflict detection;
- illegal transition leaves no `lifecycle_transition` intent;
- raw transition cannot bypass `reflect()`/`complete()` gates;
- mutation failure aborts without changing state;
- persistence failure leaves `APPLIED` and blocks silent retry;
- `PREPARED`-only operation is incomplete, not fact;
- recovery restores status, revision, evidence and scheduler bookkeeping;
- corrupted runtime checkpoint is rejected;
- missing checkpoint fails closed;
- `RecoveryManager` classifies envelopes and reports open operations;
- aborted operation IDs cannot be reused;
- crash after snapshot before commit is finalized by recovery;
- journal divergence beyond the checkpoint requires reconciliation;
- a committed operation newer than the durable checkpoint is detected;
- duplicate task/dispatch/receipt and missing-evidence validation;
- budget refund bounds.

## Baseline repairs required by the runtime

These were pre-existing defects exposed while making the suite executable and
the runtime honest:

- `brain/reconciliation_planner.py` contained literal `\n` sequences causing a
  collection-time `SyntaxError`.
- `tests/test_context_engine.py` contained the same literal-sequence defect.
- `AgentScheduler.assign` consumed budget before the slot check; a rejected
  assignment still spent budget. Budget is now checked before the slot gate.
- `TaskScheduler.assign` skipped the highest-priority ready task when the caller
  lacked its capabilities; it now refuses to invert priority.
- `ContextEngine.select(max_items=0)` ignored the bound; it now returns `[]`.
- `CognitiveStateManager` had no `checkpoint` view and no way to restore an
  explicit durable revision; both were added.
- `CycleKernel.transition` wrote transition intent before the state guard; a
  rejected transition left a false intent. State now transitions first and the
  journal is written only after success.
- Duplicate result ingestion was checked after scheduler eligibility; it is now
  checked first and reported as a duplicate without mutation.
- `TaskPlanner` lost the narrow parameter-key lesson fallback; restored.
- `tests/test_result_ingestion_compensation.py` asserted the pre-fix status on a
  deliberately inconsistent partial commit; the assertion now documents the
  actual surviving state (receipt written, compensation failed).

## Limitations and OPEN criteria

Satisfied:

- lifecycle transitions are guarded and journaled only after success;
- dispatch/start/execution are distinguished from verified completion;
- operations have prepare/apply/commit/abort with request hashing;
- journal distinguishes never-started, prepared, applied, committed, aborted,
  incomplete and reconciliation-needed;
- checkpoint validates identity, anchor, revision, lifecycle, budget,
  assignments, receipts, evidence, duplicates and gaps;
- recovery reconstructs state/revision/evidence/budget/scheduler bookkeeping and
  never replays external work;
- deterministic end-to-end and failure-injection tests pass;
- exact commit refs are recorded in the development ledger.

OPEN:

- **Distributed atomicity is not provided.** SQLite plus in-memory owners are
  not one transaction; the protocol documents crash windows instead of hiding
  them.
- **EvidenceStore remains in-memory between checkpoints.** Recovery restores the
  last checkpointed evidence set, not evidence added after it; such operations
  are `APPLIED`/incomplete.
- **Scheduler restore is bookkeeping only.** It does not re-establish an
  external executor, and `RUNNING` after recovery means "declared running before
  the crash", not "still running".
- **`result_ingestion` still writes its own sub-transaction markers** in addition
  to the runtime operation. The commit inspector covers them, but the two
  layers are not merged into one record.
- **No operator command exists** to mark an `APPLIED` operation reconciled; the
  current path is inspection plus a new operation ID.
- **Failure injection is mostly monkeypatched store methods.** One real
  subprocess crash test covers journal rollback before commit; fault-injecting
  filesystems and OS-level crashes after commit are not tested.
- **Two connections appending to one journal are tested**, but two runtimes
  executing concurrent operations across processes remain untested.

## Reliability addendum (2026-12-01)

Adversarial sequences, the cross-owner invariant auditor, boundary faults,
recovery stress, deterministic model-based sequences and the bounded fixes from
the reliability lab are documented in
`docs/ACA2_RELIABILITY_LAB_2026-12-01.md`. Code commit `c885d5d`. The most
critical open defect is that a dependent task cannot be dispatched after the
cycle enters `EXECUTING`.

## Reproduce

```powershell
cd <worktree>
python -m pytest tests -q
python -m pytest tests/test_cycle_runtime.py -q
```
