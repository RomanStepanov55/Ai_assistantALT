# ACA 2.0 reliability lab (2026-12-01)

Status: implemented on branch `aca2-runtime`, code commit `c885d5d`, based on
`origin/brain-v2` at `198f1bd`. This cycle adds adversarial integration,
model-based sequences, boundary fault injection, recovery stress and bounded
repairs. It does not add a competing runtime and does not execute agent code,
models or external processes (apart from one local Python subprocess that is
killed before a SQLite commit, described below).

## What was verified, and how

| Claim | Evidence label |
| --- | --- |
| New suite passes, full suite has no regressions | proven by test: `python -m pytest tests -q` -> **565 passed in 26.87 s** |
| Pre-fix defects existed in `198f1bd` | observed: standalone repro scripts run in a clean worktree at `198f1bd` |
| Faults at each protocol boundary leave safe states | simulated: in-process monkeypatched exceptions |
| An interrupted append leaves no partial journal row | proven by test: real subprocess exits before commit, SQLite rolls back |
| Concurrent journal appends stay one chain | proven by test: two connections, interleaved appends; pre-fix fork is inferred from deferred-transaction semantics, not reproduced |
| No distributed atomicity | not tested / explicitly out of scope |
| Multi-wave task DAG execution works | **proven by test since `ACA2_MULTI_WAVE_2026-12-01.md`**: O1 fixed; three-wave scenario runs in one cycle |

## Mutation-boundary matrix

Every boundary was inspected in source and probed by at least one test.

| Boundary | Owner(s) | Guard in place | Failure behaviour | Coverage |
| --- | --- | --- | --- | --- |
| lifecycle transition | state + journal | controller legality, revision guard, no raw `VERIFYING`/`REFLECTING`/`COMPLETED` | journal failure becomes `PartialEffectError`; operation stays `APPLIED` | `test_runtime_adversarial.py`, `test_runtime_faults.py` |
| task registration | scheduler then state | unique IDs, `PLANNING`, revision guard | state rejection removes scheduler tasks; failed compensation escalates | `test_runtime_faults.py` |
| dispatch reservation | planner + scheduler + state + budget | coordinator route, capability match, DAG, slots, budget check, state revision, `DELEGATING`/`EXECUTING` window | reservation released and budget refunded only after provable release; unprovable compensation escalates; a later wave is only planned when the previous one is resolved | `test_runtime_adversarial.py` A, `test_runtime_wave_faults.py` |
| assignment start | state + scheduler | declared dispatch record, scheduler `ASSIGNED`, task/agent identity match | precondition checked before any mutation; later failure is a partial effect | `test_runtime_adversarial.py` B |
| result ingestion | validator + state + scheduler + journal | registered agent, started assignment, duplicate check, identity match | receipt write failure closes the `result_commit_prepared` marker; scheduler failure compensates receipts | `test_runtime_faults.py`, long scenario |
| budget | `BudgetManager` shared with scheduler | check-before-consume, no negative/overrun, refund only after cancel | dispatch rejected before reservation | `test_runtime_adversarial.py` E |
| evidence | `EvidenceStore` + validator + completion | expiry and status evaluated at a supplied/default `now` | expired/downgraded evidence cannot satisfy or retain completion | `test_runtime_adversarial.py` F |
| verification entry | state + scheduler barrier | execution barrier must be satisfied | refused without state change | `test_runtime_adversarial.py` G |
| reflection | state + evidence + criteria | criteria evaluated, summary recorded before transition | malformed results refuse reflection | `test_runtime_adversarial.py` F |
| completion | state + evidence + scheduler | summary schema plus live revalidation of evidence and work | refuses with explicit reason; state stays `REFLECTING` | `test_runtime_adversarial.py` F/G |
| journal append | `LocalEventStore` | hash chain, `BEGIN IMMEDIATE`, rowid/sequence check | fork detected at append or `verify()` | `test_runtime_faults.py` H, `test_runtime_adversarial.py` H |
| operation apply/commit | `LocalEventStore` | state machine (`PREPARED -> APPLIED -> COMMITTED`, `ABORTED` only from `PREPARED`) | apply/commit failure leaves `PREPARED`/`APPLIED` for recovery | `test_runtime_faults.py` |
| checkpoint | `LocalEventStore` runtime checkpoint | checksum, anchor, revision, SHA-256 | persistence failure leaves `APPLIED` behind the anchor | `test_runtime_faults.py` |
| recovery | runtime bookkeeping | verify chain, load checkpoint, validate snapshot, classify operations, call read-only reconciliation, never replay | refusals and incomplete operations are explicit; committed+durable `APPLIED` is finalized; a failed finalization stays `APPLIED` | `test_runtime_recovery_stress.py`, `test_runtime_wave_faults.py` |

## Machine-checkable invariants

`brain/runtime_invariants.py` is a read-only auditor. It never mutates owners and
is used by tests and available to operators. Codes implemented:

- identity and duplication: `INVALID_TASK_IDENTITY`, `DUPLICATE_TASK`,
  `DUPLICATE_DISPATCH`, `MISSING_ASSIGNMENT_ID`, `DUPLICATE_ASSIGNMENT`,
  `DUPLICATE_RECEIPT`, `DUPLICATE_STARTED_ID`;
- cross-owner alignment: `UNDECLARED_DISPATCH`, `INVALID_DISPATCH_STATUS`,
  `STARTED_WITHOUT_DISPATCH`, `UNSTARTED_TERMINAL`, `SCHEDULER_STATE_MISMATCH`,
  `ASSIGNMENT_MISMATCH`, `SCHEDULER_TASK_UNDECLARED`;
- receipts: `RECEIPT_WITHOUT_DISPATCH`, `RECEIPT_FOR_ACTIVE_TASK`,
  `RECEIPT_STATUS_DIVERGENCE`, `TERMINAL_WITHOUT_RECEIPT`,
  `RECEIPT_EVIDENCE_MISSING`;
- lifecycle: `ACTIVE_TASK_AFTER_EXECUTION`, `COMPLETED_WITHOUT_SUMMARY`,
  `COMPLETED_WITHOUT_VERIFICATION`, `COMPLETED_WITHOUT_CRITERIA`,
  `COMPLETED_WITH_UNMET_CRITERIA`, `COMPLETED_WITH_UNRESOLVED`,
  `COMPLETED_WITH_FAILED_TASKS`;
- resources and durability: `NEGATIVE_BUDGET`, `BUDGET_OVERRUN`,
  `SPLIT_BUDGET`, `BUDGET_BYPASS`, `INVALID_EVIDENCE_STATUS`,
  `MISSING_EVIDENCE`, `JOURNAL_INTEGRITY`, `UNKNOWN_OPERATION_STATE`,
  `UNFINISHED_OPERATION`.

The auditor is deliberately a diagnostic, not an authority: a clean report does
not authorize retry, resume or completion.

## Adversarial sequences A-H

| ID | Scenario | Expected safe result |
| --- | --- | --- |
| A | dispatch outside `DELEGATING`, unknown task, double dispatch | explicit rejection, no reservation, no budget debit |
| B | start without a dispatch record, twice, after scheduler drift, tampered agent identity | precondition rejected before mutation; one start record maximum |
| C | ingestion before start, unknown task, wrong lifecycle | rejection without receipt |
| D | replay same `op_id`, second result for same task | idempotent replay; duplicate rejected without mutation |
| E | exhausted step budget, mismatched budget owners | dispatch blocked; `ValueError` on split budget |
| F | expired evidence, evidence downgraded/expired after reflection, work reopened after reflection | verification/completion refuse |
| G | raw gated transitions, completion without reflection, verify with unfinished work, completion without evidence | gates refuse; state unchanged |
| H | two connections appending, operator-level state tampering | one valid chain; auditor reports `DUPLICATE_RECEIPT` |

## Fault injection

Simulated in-process failures: `prepare_operation`, `apply_operation`,
`save_runtime_checkpoint`, `commit_operation`, `journal.transition`,
`state.update_state` during receipt write, `scheduler.finish`. Real process
behaviour: a child process executes an uncommitted journal insert and calls
`os._exit(9)`; the parent verifies the row was rolled back and the chain remains
valid.

Recovery stress covers: missing checkpoint, tampered checksum, invalid revision,
duplicate receipts, malformed task specs, declared-but-missing evidence, unknown
operation state, committed operation newer than the anchor, stale `APPLIED`,
unreplayed `PREPARED`, duplicate dispatch/start, receipt for a non-terminal
task, unknown task, and dependency violations.

## Defects confirmed on `198f1bd` and fixed

Repro output from a clean worktree at `198f1bd`:

```
A expired-evidence-completes: True
B completes-with-downgraded-evidence: True
C verify-with-active-task: VERIFYING RUNNING
D prepared: 1 aborted: 0
E restored: RUNNING dep: QUEUED
F tampered-start-accepted: RUNNING
```

| # | Severity | Defect | Fix | Test |
| --- | --- | --- | --- | --- |
| 1 | P0 | expired evidence satisfied verification/completion (`expires_at` ignored when `now` omitted) | `CompletionManager.evaluate(now=...)` evaluates expiry by default; `cycle_verification` and `reflection_entry` accept `now` | adversarial F |
| 2 | P0 | `EXECUTING -> VERIFYING` was a raw transition; active tasks could be verified | raw `VERIFYING` forbidden; `CycleRuntime.verify()` goes through `enter_verification` and the execution barrier | adversarial G |
| 3 | P0 | completion trusted the recorded summary after evidence was downgraded/expired or work reopened | `complete_cycle` revalidates live evidence and scheduler state; runtime requires an evidence store | adversarial F/G, long scenario |
| 4 | P1 | receipt-write failure left an orphan `result_commit_prepared` marker | abort marker appended when the receipt write fails; original exception preserved | fault test |
| 5 | P1 | `start_assignment` accepted a dispatch record whose agent/task disagreed with the scheduler | identity match enforced before any mutation; auditor reports `ASSIGNMENT_MISMATCH` | adversarial B |
| 6 | P1 | scheduler restore accepted `RUNNING`/`SUCCEEDED` with unsatisfied dependencies | `restore_from_snapshot` and checkpoint validation reject unmet dependencies | recovery stress |
| 7 | P1 | dispatch compensation swallowed cancel/refund failures | `DispatchCompensationError` and `PartialEffectError` escalate unprovable compensation | source-level, fault harness |
| 8 | P2 | concurrent writers could fork the hash chain (deferred read of the tail) | `BEGIN IMMEDIATE` before reading the tail and rowid/sequence equality check | adversarial H |
| 9 | P2 | unknown operation state was not listed as incomplete | unknown states join `incomplete_operations` | recovery stress |
| 10 | P2 | empty/invalid gapped journals produced speculative recovery paths | checkpoint/chain/checksum validation returns `restored=False` with explicit reason | faults, recovery stress |

## Deterministic model-based testing

`hypothesis` is not installed. `tests/test_runtime_model_sequences.py` implements a
seeded generator (seeds 0-19), a model of legal lifecycle actions plus illegal
probes, invariant checks after every action, and a shrinker that records the
shortest failing prefix to `failure-seed-<n>.json`. The retained artifact is only
produced on failure; the current suite is green.

## Long integration scenario

`tests/test_runtime_long_scenario.py` runs a two-task cycle: registration, two
parallel reservations, successful first ingestion, a compensated scheduler
failure on the second ingestion, a successful retry, verification, reflection,
then a real commit-boundary failure at completion. Recovery finalizes the
`APPLIED` operation, restores `COMPLETED`, reports no reconciliation and the
auditor is clean.

## Open defects and limits

| ID | Severity | Item |
| --- | --- | --- |
| O1 | **fixed (2026-12-01)** | Same-cycle DAG with dependencies was unreachable because `dispatch_task` required `DELEGATING` and the first start moves the cycle to `EXECUTING`. Fixed by allowing reservations in `DELEGATING` or `EXECUTING`, adding a deterministic wave planner, a start batch, cancellation with refund, and reconciliation; see `ACA2_MULTI_WAVE_2026-12-01.md`. |
| O2 | high | No distributed atomicity: SQLite is the only durable authority; owners are in-memory. |
| O3 | high | Evidence is in-memory between checkpoints; recovery reconstructs it from the last snapshot only. |
| O4 | medium | Recovery reports `APPLIED`/`PREPARED` operations and `CycleRuntime.reconcile()` proposes finalization candidates, but there is no mutating operator command yet; recovery remains the only writer. |
| O5 | medium | Recovery trusts the checksummed runtime checkpoint payload; it does not cross-check it against full journal replay (`RecoveryManager` remains a separate legacy path). |
| O6 | medium | No multi-process test of concurrent runtime operations; only journal appends are multi-connection tested. |
| O7 | medium | Budget accounting is caller-reported; the scheduler debits reservations but execution-time tokens are not measured. |
| O8 | low | Fault injection is in-process monkeypatching except the subprocess rollback case. |

## Files changed

- `brain/completion_entry.py`, `brain/completion_manager.py`,
  `brain/cycle_verification.py`, `brain/reflection_entry.py` — expiry and live
  revalidation.
- `brain/cycle_runtime.py` — verification boundary, start identity, checkpoint
  dependency checks, recovery classification, shared budget binding.
- `brain/cycle_dispatch.py` — explicit compensation failures.
- `brain/local_event_store.py` — write serialization and operation-state guards.
- `brain/result_ingestion.py` — balanced result-commit envelope.
- `brain/task_orchestrator.py` — snapshot dependency validation.
- `brain/runtime_invariants.py` — new read-only auditor.
- `tests/runtime_harness.py`, `tests/test_runtime_*.py` — 80 new tests.

Code commit: `c885d5d0972721217fccda789c4b80e84e0f6ae4`.
