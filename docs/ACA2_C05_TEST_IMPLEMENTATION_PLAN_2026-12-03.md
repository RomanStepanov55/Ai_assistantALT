# ACA 2.0 — C05 Adversarial Test Implementation Plan

Date: 2026-12-03  
Branch: `brain-v2`  
Status: **TEST PLAN ONLY — NOT IMPLEMENTED**  
Parent: [C05 Recovery Integrity Contract](ACA2_C05_RECOVERY_INTEGRITY_CONTRACT_2026-12-03.md)

## 1. Purpose

Translate the 62-case C05 acceptance matrix into an implementation-ready pytest structure. This plan is intentionally separate from runtime implementation. It can be independently reviewed before code changes begin.

Verified repository baseline: GitHub Actions run [47273575486](https://github.com/RomanStepanov55/Ai_assistantALT/actions/runs/47273575486) checked out `brain-v2` at commit `aaa07080e8c19273d52cddcfcc72f4fd1e702698` and ran `python -m pytest tests/ -x -q`: **672 passed in 12.92s**. This is the repository's pre-C05 baseline, not C05 coverage; none of the 62 C05 acceptance-case tests are included yet. A separate 672-test result from an external sandbox must not be conflated with this verified GitHub Actions run. Preserve existing coverage and add the C05 tests; before implementation is accepted, run the full suite again in the actual checkout and record the commit, environment and result.

## 2. Proposed test-file ownership

These are proposed new test modules, not existing APIs:

| Proposed test module | Contract cases | Primary responsibility |
|---|---|---|
| `tests/test_operation_journal_integrity.py` | T01–T05 | Operation row ↔ journal binding, request hash, kind, result digest, marker cardinality/order |
| `tests/test_result_commit_state_machine.py`, `tests/test_cycle_runtime.py` | T06–T09, T25–T30, T42–T45, T49, T54–T61 | Compensation proof schema/owner coverage, retry parity, scheduler partial mutation, ingest_result-only outer/inner protocol linkage including actual adapter refusals before inner prepare, owner locks and external-truth boundary |
| `tests/test_cognitive_state_manager.py` | T54 | Full cycle_state mutex coverage for all public mutators and observation APIs |
| `tests/test_budget_manager.py` | T55 | Dedicated budget mutex, encapsulated usage/limits, direct concurrent mutation and lock-order checks |
| `tests/test_task_orchestrator.py` | T57 | Scheduler configuration immutability and fixed budget binding during compensation lease |
| `tests/test_cycle_runtime.py`, `tests/test_result_commit_state_machine.py` | T58–T59 | Full outer operation lock lease, SQLite ordering, locked precondition revalidation and TOCTOU race refusal |
| `tests/test_evidence_journal_integrity.py` | T10–T11 | Evidence row ↔ marker checksum/status chain |
| `tests/test_checkpoint_integrity.py` | T12–T14 | Legacy/runtime parity, anchor binding, strict schema/generation/revision |
| `tests/test_runtime_recovery_fail_closed.py` | T15–T18, T50–T51 | Malformed statuses/types, multi-finalization protocol, snapshot identity |
| `tests/test_reconciliation_proposals.py` | T19–T21, T36–T38, T47–T48, T53 | Preview staleness, trusted server expiry, idempotency, concurrent confirmation, crash boundaries and canonical digest parity |
| `tests/test_recovery_no_external_replay.py` | T22 | Repeated inspection/recovery never invokes workers/tools/network callbacks |
| `tests/test_claim_truth_separation.py` | T23 | Execution bookkeeping never promotes unsupported claims |
| `tests/test_recovery_scan_limits.py` | T24 | Bounded scan returns INCOMPLETE, never CLEAN |

## 3. Existing modules to extend

| Existing module | Add coverage |
|---|---|
| `tests/test_recovery_audit.py` | Replace fake-only clean-path confidence with real temporary `LocalEventStore` integration; mismatched operation/evidence rows must block readiness; wrong cycle/revision identity must block |
| `tests/test_recovery_manager.py` | Compatibility adapter parity with canonical inspector; malformed operation envelope and compensation outcomes |
| `tests/test_journal_commit_inspector.py` | Ensure any retained adapter reports exactly the same canonical result-commit findings |
| `tests/test_result_ingestion_compensation.py` | Inject a scheduler finish that mutates then raises; assert state-only rollback is not classified as full compensation |
| `tests/test_runtime_adversarial.py` | Malformed dispatch/result status values and exception-to-finding behavior |
| `tests/test_runtime_durability.py` | Row-only request/result/evidence/checkpoint mutation; cross-process durable invariants |
| `tests/test_runtime_reconciliation.py` | Cross-owner identity and checkpoint/scheduler/evidence parity |
| `tests/test_cycle_runtime.py` | T17; automatic finalization snapshot barrier T46 | Multi-candidate partial finalization and stale automatic-finalization refusal |
| `tests/test_local_event_store.py` | Store-level strict validation and anchor/checksum regression tests |

## 4. Fixture design

Use real temporary SQLite files for every persistence-integrity test. Avoid a FakeStore for end-to-end claims.

### 4.1 Common fixtures

- `tmp_path`-backed `LocalEventStore` with deterministic close/reopen helpers.
- One valid cycle checkpoint with stable cycle ID, task spec, dispatch record, started assignment and known revision.
- One valid scheduler snapshot matching that state.
- Helpers that create operation prepare/apply/commit sequences through public store APIs.
- Helpers that create result-commit envelopes through the actual ingestion boundary and journal bridge.
- Helpers that create one evidence record and multiple allowed status transitions.
- A deterministic clock or explicit timestamps where ordering is under test.
- A worker/tool spy whose call counter must remain zero throughout recovery tests.

### 4.2 Raw-database mutation discipline

For table/journal mismatch tests:
1. create a valid baseline through public APIs;
2. close/reopen the store if necessary;
3. mutate exactly one durable row field through the SQLite connection;
4. leave the journal untouched unless the test explicitly mutates a marker;
5. assert the canonical inspection returns the expected typed finding;
6. assert no write, worker call, external action or silent repair occurred.

Do not use a mutation helper that also rewrites the journal unless the test is specifically validating a coordinated tamper scenario.

### 4.3 Process/crash fixtures

Reuse the existing runtime child-process harness patterns where practical. For each crash boundary, child process must exit without cleanup after the injected point. Parent reopens the same database and inspects it. Assert all-or-nothing transaction semantics and no external callback replay.

## 5. Detailed case mapping

### 5.1 Operation journal — `test_operation_journal_integrity.py`

- T01: change `operations.request` only; expected REQUEST_HASH_MISMATCH.
- T02: change row kind/hash or prepare marker kind/hash only; expected MARKER_IDENTITY_MISMATCH.
- T03: alter stored result without matching applied/terminal result digest; expected RESULT_DIGEST_MISMATCH.
- T04: make applied/committed/aborted marker kind differ from row; expected MARKER_KIND_MISMATCH.
- T05: orphan/duplicate/terminal-without-prepare or contradictory terminal marker must return `RECOVERY_REFUSED` with `non_resolvable=true`; a single missing non-terminal marker with otherwise valid chain returns `REVIEW_REQUIRED` with `non_resolvable=false`. Assert exact code/classification, not an either/or outcome.

Each case should assert the finding code, affected op_id, relevant sequence references and non-clean classification.

### 5.2 Result commit — `test_result_commit_state_machine.py`

- T06: a versioned per-owner compensation proof followed by a new local ingestion attempt with a new op_id and the same verified result digest; accepted only if every owner is covered and task/agent/state checks pass. A historical standalone boolean true must remain unresolved.
- T07: compensation false/missing/null/string/list/dict followed by retry; expected UNRESOLVED_ABORT and retry refusal.
- T08: commit then a new prepare for the same task/envelope identity; expected exactly `DUPLICATE_PREPARE`. DUPLICATE_TERMINAL is for a duplicate terminal marker, not a prepare after terminal.
- T09: run the same event sequence through every compatibility inspector; canonical findings must be identical.
- T25: monkeypatch scheduler.finish to call the real finish (mutating status/outcome) and then raise. Exercise the positive compensation path: restore through the versioned full scheduler API, take a fresh live compensation snapshot, and require exact digest equality before the abort can be classified COMPENSATED_ABORT.
- T30: repeat the mutation-then-raise scenario but force scheduler restoration to fail or leave a mismatch while cycle-state receipt rollback succeeds. Assert compensation remains UNRESOLVED_ABORT and the outer operation cannot be finalized. Reopen/reconstructing the scheduler must not upgrade the missing live proof.
- T26: mismatched task_id, agent_id, op_id, request hash or result digest between inner envelope and outer operation; expected RESULT_ENVELOPE_OPERATION_MISMATCH.
- T27: terminate the process after the durable result-commit prepare marker but before the terminal marker. After reopen, local re-ingestion is permitted only from the same verified durable request with a new outer op_id; assert the worker/tool/network spy remains at zero. If the durable request or its identity/digest cannot be verified, expect UNRESOLVED_ABORT and no retry.
- T28: enumerate every pair in contract §8.3 and assert exactly the code in §9.1's per-cell oracle table. `MISSING_NONTERMINAL_MARKER` is T05-only and must never appear in T28. Include each PREPARED × absent/PREPARED IN_PROGRESS case, every review cell, every refusal cell, malformed accepted, the legal T29 pair and terminal-prepare reuse; reject every alternative code. Add real `CycleRuntime.ingest_result()` adapter fixtures for duplicate-result, unregistered-agent, assignment/dispatch mismatch and missing-dispatch refusals that return `accepted=False` before an inner `result_commit_prepared`. For each fixture, assert zero state/scheduler mutation, outer operation state `COMMITTED` with `accepted is False` and inner envelope absent when the adapter commits that ordinary refusal, then require the exact §8.3/§9.1 result `CROSS_PROTOCOL_STATE_MISMATCH` / `RECOVERY_REFUSED` and cycle-level CLEAN blocked. Also assert reason-string changes cannot turn the refusal into a clean result or alter its classification; the adapter must use a typed outcome, not substring matching. If implementation instead refuses to commit the outer operation, assert its exact typed refusal/terminal policy and still require no CLEAN classification. Reject every alternative code or clean outcome.
- T29: accepted=False plus a valid versioned per-owner compensated-abort envelope may commit the outer command outcome, but must never classify the task as successful. A legacy boolean true is not sufficient.
- Additional retry identity test: same old op_id returns cached outcome; new op_id is required for a new local ingestion attempt.

### 5.3 Evidence — `test_evidence_journal_integrity.py`

- T10: mutate evidence payload and matching row checksum while journal remains unchanged; expected EVIDENCE_JOURNAL_ROW_MISMATCH.
- T11: remove, duplicate, reorder or fork update markers; break previous_checksum, checksum, status_from or status_to; expected EVIDENCE_HISTORY_INVALID.
- Assert evidence status cannot become SUPPORTED without the existing evidence policy and independent provenance.

### 5.4 Checkpoint — `test_checkpoint_integrity.py`

- T12: make legacy and runtime checkpoint payload/anchor/generation disagree; expected CHECKPOINT_PARITY_MISMATCH.
- T13: point checkpoint at wrong-cycle event or wrong event hash; expected CHECKPOINT_ANCHOR_MISMATCH.
- T14: invalid schema version, bool-as-int revision/generation, malformed payload, invalid checksum or missing required extras; expected RECOVERY_REFUSED.
- Verify there is no silent fallback to a legacy checkpoint when runtime checkpoint is corrupt.

### 5.5 Runtime fail-closed — `test_runtime_recovery_fail_closed.py`

- T15: receipt status missing, null, list, dict, non-string or unknown paired with FAILED scheduler; expected MALFORMED_RESULT_STATUS.
- T16: dispatch task_id/status values list/dict/null; recover returns typed finding and does not raise.
- T17: two or more safe APPLIED candidates; inject failure on the second bookkeeping commit. Assert exactly one `decide` step, the first committed operation remains visible, the report describes partial finalization, and it does not claim all candidates finalized or zero mutations.
- T18: state snapshot cycle ID/revision differs from requested candidate; expected SNAPSHOT_IDENTITY_MISMATCH.

### 5.6 Operator reconciliation — `test_reconciliation_proposals.py`

- T19: preview then change journal head, generation, revision, evidence status, schema or policy; confirm returns STALE_PROPOSAL and writes nothing.
- T20: same proposal/idempotency key confirmed twice and concurrently by separate processes; exactly one decision event.
- T21: process termination at each confirmation write boundary; database contains either no decision or one complete decision, never partial decision + row mismatch.

### 5.7 No replay / truth boundary

- T22: invoke inspection, preview, confirm and repeated recovery with a worker spy; worker/tool/network call counter remains zero.
- T23: create a committed execution receipt whose claims have no supporting evidence; local execution bookkeeping may be recorded, but claim status remains unverified.

### 5.8 Boundedness

- T24: exceed event/row/byte/time scan budget; return INCOMPLETE_SCAN with cursor and never CLEAN. Verify pagination cursor binds to the same journal head.



### 5.9 Additional adversarial edge cases — T31–T48

- T31: construct a historical result_commit_aborted marker with compensation_succeeded=true but no versioned per-owner record; after reopen, expect UNRESOLVED_ABORT and no retry/T29 acceptance.
- T32: create operation and result-envelope identifiers where op_id equals task_id; assert separate key namespaces and that a terminal marker cannot pop or overwrite the unrelated envelope.
- T33: inject reason strings containing needs_reconciliation and compensation succeeded without the corresponding typed state/proof; assert the string cannot alter commit or compensation decisions.
- T34: append an unknown event type with a correctly recomputed valid hash chain; expect RECOVERY_REFUSED, not silent ignore.
- T35: mutate evidence row recorded_seq to point to a different event while preserving its row-local payload checksum; expect EVIDENCE_HISTORY_INVALID.
- T36: confirm exactly at/after proposal expiry; expect STALE_PROPOSAL and assert zero database writes.
- T37: tamper with client-supplied proposal write-set/event list; assert server recomputes from stored typed request and policy, rejects tampering, and writes no unauthorized event.
- T38: reuse an idempotency key in a different cycle; assert no cross-cycle decision is returned or mutated.
- T39: inject failure while appending the inner abort marker so the outer operation becomes ABORTED while inner state remains PREPARED/absent; expect REVIEW_REQUIRED and no compensation inference/replay.
- T40: part of T25/T30's crash fixture: after scheduler mutation-then-raise and state rollback, close/reopen SQLite and reconstruct scheduler; assert reconstructed state is not accepted as per-owner compensation proof.

- T41: append a valid prepare + committed terminal + second terminal for the same task. Assert DUPLICATE_TERMINAL. In a separate fixture with terminal and no prepare, assert TERMINAL_WITHOUT_PREPARE. Run both through every compatibility inspector and require identical canonical codes.
- T42: enforce owner-specific closed proof schema. Both owners require owner_type, before_digest, after_digest, restored and snapshot_source. Only cycle_state has strict non-bool before_revision/after_revision; scheduler revision fields are forbidden because AgentScheduler has no revision. Invalid schema/source/revision transition or scheduler revision field → `RECOVERY_REFUSED`; missing baseline/owner, false restored, producer after digest, digest mismatch, unavailable live API/lock or reconstructed snapshot → `UNRESOLVED_ABORT`. No retry/T29. Positive fixture binds prepare baselines before mutation.
- T43: validate initialize and other non-ingest_result operations without an inner result envelope; attach one deliberately and assert RESULT_ENVELOPE_OPERATION_MISMATCH.
- T44: for APPLIED × COMMITTED use accepted=False, missing, null, integer and string values; assert RECOVERY_REFUSED and zero finalization writes. Strict True is the only eligible accepted value.
- T45: attach a local receipt/acknowledgement through ATTACH_EVIDENCE; assert C05 inspection always reports external_outcome_status UNKNOWN.
- T46: inspect an eligible APPLIED candidate, then mutate generation/revision/journal head before the finalization transaction; assert the internal finalizer rechecks under BEGIN IMMEDIATE and returns STALE_FINALIZATION_CANDIDATE with zero writes.
- T47: set client clock before/after expiry and server clock exactly at expiry; only trusted server time decides, with server_now >= expires_at returning STALE_PROPOSAL.
- T48: compare request digest produced by all validators for the same canonical payload; both must use the exact LocalEventStore.request_hash/_canonical path and reject alternate serialization.
- T49: reject self-certified/forged abort proof, altered prepare baseline, reconstructed scheduler, missing owner lock, omitted scheduler allocator state and any synthetic scheduler revision. Positive path: the runtime-lifetime process lease from T62 is already held; acquire adapter mutexes in fixed order (cycle_state then scheduler then budget) before baseline capture, yielding the complete order process_runtime_lease → cycle_state → scheduler → budget → SQLite; commit result_commit_prepared with full canonical before-snapshot payloads and validator-computed digests for both owners before mutation; hold all locks through mutation/rollback and abort verification. The abort marker stores validator-observed canonical after-snapshot payloads plus computed digests; reopen may verify these bytes but may not create live proof from reconstructed owners. For cycle_state, digest checkpoint content excluding runtime revision; accept only no successful update_state call with delta 0, or exactly one successful forward update_state plus one successful rollback update_state with delta +2 and exact restored digest. The state lock covers update_state, set_step_lists, set_evidence_ids, transition, replace_budget_snapshot and status/revision/checkpoint/snapshot reads. For scheduler, current snapshot()/restore_from_snapshot() is insufficient: add versioned compensation_snapshot()/restore_compensation_snapshot() covering task records, canonical task_specs_digest, exact _assignment_ids, monotonic _counter and max_parallel. Lock all scheduler mutators/derived-state readers; capture the referenced BudgetManager object identity and full limits/usage snapshot under a dedicated budget lock, and require equality through abort append. Include the released-highest-ID fixture. Obtain a fresh full scheduler compensation_snapshot and require exact digest equality. Open BEGIN IMMEDIATE only for post-compensation live snapshots plus abort append/commit while all owner/dependency locks remain held. If any mutation path bypasses the shared lock, do not accept compensation.
- T50: create a cycle containing a valid PREPARED × absent or PREPARED × PREPARED operation pair alongside otherwise clean records. Cycle aggregation must emit CYCLE_HAS_IN_PROGRESS_OPERATION and never CLEAN_BOOKKEEPING. Extend T17: after one candidate is finalized and the next fails, assert PARTIAL_FINALIZATION/REVIEW_REQUIRED and no cycle-level CLEAN.
- T51: exercise automatic finalization for non-ingest APPLIED operations. Missing `accepted` is valid for non-ingest and must not be coerced to True; any `accepted` field on a non-ingest operation yields UNEXPECTED_ACCEPTED_FIELD/RECOVERY_REFUSED. For ingest_result, only strict JSON True is eligible.
- T52: table-drive every registered finding code against the closed policy map; assert each code has exactly one classification/resolution. Assert CROSS_PROTOCOL_STATE_MISMATCH is always RECOVERY_REFUSED; OUTER_INNER_STATE_INCOMPLETE and MISSING_NONTERMINAL_MARKER are REVIEW_REQUIRED, but MISSING_NONTERMINAL_MARKER is emitted only by T05; CYCLE_HAS_IN_PROGRESS_OPERATION is the cycle-level blocker for PREPARED pairs. Unknown code defaults only to RECOVERY_REFUSED.
- T53: during preview, reject any client-supplied expiry/TTL as `MALFORMED_PROPOSAL_EXPIRY`; obtain one SQLite timestamp in the proposal-store transaction and persist `expires_at_utc_epoch_seconds = preview_now + SERVER_POLICY_TTL_SECONDS`. Assert client cannot choose/extend expiry. Confirm obtains exactly one new SQLite timestamp inside BEGIN IMMEDIATE; strict non-bool integer epoch seconds; equality is stale; no runtime/client clock or second read is consulted.

- T54: while C05 holds the cycle_state lock, concurrently attempt every CognitiveStateManager mutator (update_state, set_step_lists, set_evidence_ids, transition, replace_budget_snapshot) and read API (status, revision, checkpoint, snapshot). Assert each serializes on the same lock, no mutation occurs mid-proof, no mixed snapshot is returned, and only the ingestion adapter's typed update_state receipts contribute to the 0/+2 rule.
- T55: while the runtime-lifetime process lease and C05 cycle_state → scheduler → budget locks are held, concurrently call BudgetManager consume, refund, check, remaining and snapshot; assert they serialize, exact object identity and full limits/usage snapshot remain unchanged. Attempt `budget.usage.steps = ...`, direct assignment to `budget.usage`, mutation of the object returned by consume/refund, and `budget.limits = ...`; each bypass must be rejected or unable to affect internal state. Exercise concurrent scheduler.assign() (scheduler→budget order) and direct budget calls; enforce process_runtime_lease → cycle_state → scheduler → budget → SQLite order with a bounded deadlock timeout. Any bypass, mutation or lock-order violation must produce UNRESOLVED_ABORT, never a successful proof.
- T56: enable the proposed mutexes on the actual nested call graph. Exercise AgentScheduler.ready_tasks() → dependency_ready() → _refresh_blocked(), assign()/finish()/cancel()/status() → _refresh_blocked(), and BudgetManager.consume() → check(). Also execute a complete CycleRuntime.ingest_result() success path and compensation/failure path while the outer lease is held; include CycleRuntime.cycle_id, _run(), _persist_snapshot(), state.snapshot()/revision, scheduler snapshots/configuration and BudgetManager.snapshot(). Assert every path completes under strict timeouts using either reentrant locks or private already-locked helpers; any self-deadlock fails the implementation gate.
- T57: while a result-ingestion compensation lease holds scheduler/budget locks, attempt to assign scheduler.max_parallel and scheduler.budget directly, replace the budget object, and invoke any supported reconfiguration API. Direct rebinding must be rejected; if a controlled API exists, it must block/serialize and be unavailable during the lease. Verify the budget object identity used for the before/after snapshot cannot change and the task_specs_digest cannot change while the lease is held. Any unexpected configuration change yields UNRESOLVED_ABORT.
- T58: instrument `CycleRuntime.ingest_result()` and its store/owner calls. Assert the runtime-lifetime process lease is already held and cycle_state → scheduler → budget locks are acquired before `_run()` writes outer `operation_prepared`; the same lease remains held across inner result prepare/terminal, state/scheduler mutations, outer `operation_applied`, runtime checkpoint persistence, and outer commit or abort. Inject failures at each boundary; no owner lock may be acquired while SQLite is held, and no owner lease may be released before the outer terminal write.
- T59: prepare valid result input, then inject a competing state/task/dispatch/budget-identity change immediately before the ingestion lease is acquired. Under the lease, re-read canonical snapshots and revalidate EXECUTING cycle status, active RUNNING assignment, task/agent identity, duplicate-result guard, dispatch parity, task-spec/config digest and budget identity. Each stale case must produce a typed refusal with zero owner mutations, no inner prepare marker and no worker replay.
- T60: construct `CycleRuntime` with a `BudgetManager` while `AgentScheduler.budget` is unset; assert `CycleRuntime.__init__()` uses the explicit `bind_budget_once()` API and the scheduler exposes the same object read-only. Assert the one-time bind fails after task registration/assignment or after any runtime operation begins, and a second bind or replacement with another manager is rejected. Preserve the existing mismatch-construction failure.
- T61: construct CycleRuntime with (a) a runtime-only budget, (b) a scheduler-only budget, and (c) both references equal; assert one canonical object identity is used by scheduler and runtime and persisted by `_persist_snapshot()`. Reject mismatched objects. While the outer lease is held, attempt to reassign runtime.state, scheduler, store, journal, budget, evidence, validator, agents and coordinators; all references must be read-only or the operation must detect identity mismatch before any further mutation/write. Verify no operation can silently switch to an unleased owner or different journal/store.

Every test uses a real temporary SQLite file, closes/reopens where indicated, and asserts no worker/tool/network callback. T25, T30 and T40 must not use a FakeStore for the recovery decision.

### 5.10 Source ownership for T31–T61

| Cases | Test module | Existing source/owner under test |
|---|---|---|
| T31, T42 | `tests/test_result_commit_state_machine.py` | `brain/result_ingestion.py`, `brain/cycle_runtime.py`, `brain/local_event_store.py` |
| T32 | `tests/test_recovery_manager.py` | `brain/recovery_manager.py` envelope identity namespace |
| T33 | `tests/test_result_ingestion_compensation.py`, `tests/test_runtime_durability.py` | `brain/result_ingestion.py`, `brain/cycle_runtime.py` typed outcomes |
| T34 | `tests/test_local_event_store.py`, `tests/test_recovery_manager.py` | `brain/local_event_store.py`, `brain/recovery_manager.py` event vocabulary |
| T35 | `tests/test_evidence_journal_integrity.py` | `brain/local_event_store.py` evidence `recorded_seq` binding |
| T36–T38, T47–T48 | `tests/test_reconciliation_proposals.py`, `tests/test_operation_journal_integrity.py` | proposed C05 proposal store/validator; shared `_canonical` and `LocalEventStore.request_hash` |
| T39 | `tests/test_result_commit_state_machine.py` | `brain/cycle_runtime.py`, `brain/result_ingestion.py` outer/inner abort ordering |
| T40 | `tests/test_result_commit_state_machine.py` | `brain/cycle_runtime.py`, `brain/task_orchestrator.py`, `brain/local_event_store.py` close/reopen reconstruction |
| T41 | `tests/test_journal_commit_inspector.py`, `tests/test_result_commit_state_machine.py` | `brain/journal_commit_inspector.py`, canonical result-commit state machine |
| T43–T45 | `tests/test_result_commit_state_machine.py` | `brain/cycle_runtime.py`, `brain/result_ingestion.py`, C05 `external_outcome_status` policy |
| T46 | `tests/test_cycle_runtime.py`, `tests/test_reconciliation_proposals.py` | proposed policy-gated finalizer and checkpoint/journal snapshot barrier |
| T49 | `tests/test_result_commit_state_machine.py`, `tests/test_task_orchestrator.py` | `brain/result_ingestion.py`, `brain/cycle_runtime.py`, `brain/local_event_store.py`, `brain/cognitive_state_manager.py`, `brain/task_orchestrator.py`; adapter mutex coverage, cycle_state update_state receipts, scheduler compensation_snapshot/restore_compensation_snapshot including task-spec fingerprint, allocator state, unchanged budget boundary and durable before/after snapshot payload integrity |
| T50 | `tests/test_cycle_runtime.py`, `tests/test_recovery_audit.py` | cycle aggregate classifier, open-operation enumeration and partial-finalization outcome |
| T51 | `tests/test_cycle_runtime.py`, `tests/test_operation_journal_integrity.py` | kind-aware automatic finalizer; ingest_result-only accepted predicate |
| T52 | `tests/test_recovery_audit.py`, `tests/test_operation_journal_integrity.py` | closed finding-code registry and single canonical finding policy |
| T53 | `tests/test_reconciliation_proposals.py` | SQLite proposal issuance + confirmation transactions, server-side TTL policy, strict UTC epoch-seconds expiry schema |
| T54 | `tests/test_cognitive_state_manager.py`, `tests/test_result_commit_state_machine.py` | `brain/cognitive_state_manager.py`; lock closure across all five mutators and status/revision/checkpoint/snapshot reads; concurrent bypass attempts and typed receipt integrity |
| T55 | `tests/test_budget_manager.py`, `tests/test_task_orchestrator.py`, `tests/test_result_commit_state_machine.py` | `brain/budget_manager.py`, `brain/task_orchestrator.py`; dedicated budget mutex, immutable/defensive usage, guarded limits/binding, consume/refund concurrency, budget snapshot/object identity equality and global lock-order/deadlock stress |
| T56 | `tests/test_budget_manager.py`, `tests/test_task_orchestrator.py`, `tests/test_result_commit_state_machine.py` | Existing nested call graph under proposed mutexes; bounded-timeout reentrancy/deadlock checks for scheduler and budget operations |
| T57 | `tests/test_task_orchestrator.py`, `tests/test_result_commit_state_machine.py` | `brain/task_orchestrator.py`; immutable max_parallel and budget binding, lock-aware reconfiguration refusal during compensation lease, stable task_specs_digest |
| T58 | `tests/test_cycle_runtime.py`, `tests/test_result_commit_state_machine.py` | `brain/cycle_runtime.py`, `brain/result_ingestion.py`; acquire owner lease before outer operation prepare and hold through durable checkpoint and outer terminal marker |
| T59 | `tests/test_cycle_runtime.py`, `tests/test_result_ingestion_compensation.py` | `brain/cycle_runtime.py`, `brain/result_ingestion.py`; locked revalidation of all ingestion preconditions and TOCTOU race injections |
| T60 | `tests/test_task_orchestrator.py`, `tests/test_cycle_runtime.py` | `brain/task_orchestrator.py`, `brain/cycle_runtime.py`; one-time scheduler budget binding, read-only reference, existing runtime injection compatibility and post-initialization rebind refusal |
| T61 | `tests/test_cycle_runtime.py`, `tests/test_result_commit_state_machine.py` | `brain/cycle_runtime.py`, `brain/evidence_validator.py`; read-only collaborator references, stable identity under lease, validator.store identity (including validator-without-evidence rejection) and canonical budget resolution for scheduler-only/runtime-only construction |

### 5.11 Same-host multi-process runtime ownership — T62

- Create a real temporary file-backed SQLite database and two independent processes. Each process constructs its own LocalEventStore, CognitiveStateManager, AgentScheduler and CycleRuntime for the same database/cycle. Verify LocalEventStore exposes an immutable database_identity containing the strict canonical real path and opened file's (st_dev, st_ino). Prove relative/absolute, symlink and hard-link aliases converge on one lease (hard links intentionally share the same identity). Replace/unlink the database path while a runtime is open and assert the next protected operation/recovery fails closed before cycle writes. `:memory:`/unnamed stores must fail closed for this cross-process runtime mode.
- Have process A construct CycleRuntime and retain its runtime-lifetime lease. Process B attempts to construct another CycleRuntime for the same database/cycle and invoke a runtime mutation. Construction must receive a typed busy/ownership refusal before budget binding, outer operation_prepared or owner mutation; its owner snapshots and database event/operation counts remain unchanged. Repeat with a duplicate runtime object in the same process to prove the process-local registry as well as the OS lock.
- Terminate process A abruptly while its runtime-lifetime lease is held. Verify the OS/runtime lease is released by process termination rather than by deleting a PID/lock file or relying on a timeout.
- Process B constructs a successor runtime and acquires the lease, but its pre-existing in-memory snapshot must not authorize mutation. If a durable checkpoint exists, it must call the canonical recovery/reconciliation path and load the latest durable checkpoint/generation. Write authority must bind to the exact recovered owner graph, including an EvidenceValidator whose store is the exact adopted EvidenceStore: a report-only recover() that returns separate restored owners must not authorize mutation through stale constructor collaborators or a validator still bound to the old evidence store. Exercise the supported resume/adoption path with nontrivial task, assignment, evidence, budget and validator state; perform a subsequent mutation and prove every recovered field is preserved and validator.store is the adopted evidence object. Attempting to mutate before recovery or through a non-adopted runtime must fail with zero writes.
- Exercise explicit idempotent close() and context-manager exit. Close must permanently disable mutation and recovery-with-write-side-effects. A concurrent close must not release the OS lease while an operation is in flight: prevent new operations once closing begins and drain or explicitly refuse close until all protected operations reach their outer terminal marker. Constructor failure after lease acquisition must release the lease. Verify the runtime closes only its lease and does not close caller-owned LocalEventStore/state/scheduler/budget objects.
- Migrate existing lifecycle callsites as part of T62, not as optional cleanup: update tests/runtime_harness.py and every shared fixture/helper to close runtimes deterministically; close the first runtime before constructing a same-process successor for the same database/cycle; close runtimes in test_cycle_runtime.py and test_runtime_durability.py before closing their stores; and close normally returned runtimes from tests/runtime_multiprocess.py::recover(). Abrupt-kill fixtures must intentionally skip cleanup only in the killed child. Add a suite-level check that no lease registration remains after normal test teardown.
- Distinguish LocalEventStore connection/schema bootstrap (PRAGMAs and idempotent DDL, before CycleRuntime exists) from cycle-scoped writes. Assert the process lease is held before the first cycle operation prepare, owner mutation, evidence/journal event or checkpoint write; do not claim it protects earlier store bootstrap unless a separate database-open lock is added.
- Repeat the exclusion assertion with two independent SQLite connections and a bounded timeout. Assert no worker/tool/network callback, no duplicate outer prepare, and no stale checkpoint overwrite.
- Do not use FakeStore or a shared in-process mutex as a substitute for the cross-process lease.

## 6. Test implementation order

1. Pure operation/result/evidence/checkpoint validators with small table-driven unit tests.
2. Real-store integration tests for row ↔ journal reconciliation.
3. RecoveryAudit composition tests with real SQLite stores.
4. Implement the foundational T62 lease slice before any dependent lock tests: immutable canonical database identity; process-local duplicate registry; OS-level same-host lock; fail-closed and exception-safe construction; explicit close/context-manager lifecycle; post-close refusal; and deterministic migration of every production/test runtime callsite and fixture. Validate this slice independently.
5. Implement and test owner/dependency locks. Only after step 4 may T49, T55 and T58 be enabled, because each requires the runtime-lifetime lease to already be held.
6. CycleRuntime adapter tests and no-external-replay spy.
7. Preview/confirm transaction, stale-proposal, idempotency and multiprocess tests.
8. Crash-boundary tests, including the complete T62 two-process/process-death/successor-recovery matrix.
9. Full existing suite and all new tests in CI.

## 7. Non-negotiable assertions

Every failure-path test should assert:
- no external work is replayed;
- no unverified result is marked successful;
- no claim is promoted from bookkeeping alone;
- no source row/event is silently deleted or rewritten;
- a malformed input produces a typed finding rather than an uncaught exception;
- a partial scan cannot be classified CLEAN;
- repeated calls are idempotent or explicitly unresolved.

## 8. Handoff to DeepSeek V4.1 Flash

DeepSeek's future task is to adversarially review this test implementation plan after the Grok source/contract review is reconciled. It must not write code or change the repository. It should identify missing fixture states, false-positive test assertions, test cases that accidentally exercise only a mock, and cases where the test itself could invoke external work. Its output is a review report with exact test IDs and suggested amendments.

## 9. Status boundary

No test code for these 62 C05 contract cases has been written. The latest verified pre-C05 repository baseline is 672 passing tests at commit `6cbccee5efddc7aea8c1060590eb99cd39197147` (GitHub Actions run 47289844185); later changes in this branch are documentation-only. This is not C05 coverage. C05 implementation remains blocked on independent review and contract freeze.


### T62 source ownership

| Case | Test module | Existing source/owner under test |
|---|---|---|
| T62 | tests/test_runtime_process_lease.py, tests/runtime_harness.py, tests/test_runtime_multiprocess.py, tests/test_cycle_runtime.py, tests/test_runtime_durability.py | brain/cycle_runtime.py, brain/local_event_store.py, brain/evidence_validator.py; same-host process ownership, canonical database identity, separate SQLite connections, fail-closed admission, process-death release, exception-safe construction, explicit close/context-manager lifecycle, existing caller migration and recovery-owner/validator adoption before successor mutation |
