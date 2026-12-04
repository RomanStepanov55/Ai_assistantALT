# ACA 2.0 — C05 Source and Policy Audit

Date: 2026-12-03  
Branch: `brain-v2`  
Status: **SOURCE AUDIT COMPLETE — CONTRACT DRAFT READY FOR ADVERSARIAL REVIEW**  
Scope: recovery readers, operation journal, result-commit ingestion, checkpoint/evidence persistence, audit composition, policy boundaries.  
Implementation: not started in this audit.

## 1. Executive conclusion

The repository has two distinct recovery readers and an audit composer that defaults to the legacy reader. The current runtime reader has stronger checks, but its operation verifier does not bind all mutable operation-row content to the journal. Result-commit abort semantics are inconsistent across modules, and evidence row checksums are not reconciled against the journal history. The read-only audit does not compose the strongest available operation verifier or an evidence-journal verifier, and it does not bind the supplied state/scheduler snapshots to the requested cycle/candidate identity.

The correct response is not a permissive patch to either reader. C05 needs one canonical, read-only integrity inspection and a separate, explicitly authorized reconciliation boundary. Both legacy and current entry points must delegate to the same validation/policy engine during migration. The audit must never be treated as proof of external outcome or permission to resume.

## 2. Source inventory and entry points

All 157 Python files in the target branch were scanned (84 non-test source files and 73 test files). Direct production references to the audited recovery/checkpoint/evidence symbols are limited to:

- `brain/cycle_runtime.py`: runtime checkpoint persistence/read, operation-journal verification, evidence load, `CycleRuntime.recover()`.
- `brain/journal_integrity.py`: `verify_operation_journal()`.
- `brain/local_event_store.py`: journal, operation, legacy/runtime checkpoint and evidence storage.
- `brain/recovery_audit.py`: `audit_recovery_path()`, defaulting to `RecoveryManager`.
- `brain/recovery_manager.py`: legacy checkpoint reader and event replay.
- `brain/recovery_protocol.py`: recovery protocol vocabulary/reference.
- `brain/runtime_reconciliation.py`: runtime checkpoint/evidence reads used by the runtime reconciliation helper.

No other production Python file matched the direct symbol scan. Terminal and Pult live entrypoint modules were included; neither instantiates either recovery service. Test references occur in the runtime harness/child processes and the recovery, journal, checkpoint, durability and reconciliation tests.

The repository's default branch is `main`; the audited ACA 2.0 sources are on `brain-v2`. Reviewers must open branch-specific links.

## 3. Confirmed source findings

### C05-SRC-01 — two recovery authorities remain active

- `brain/recovery_manager.py::RecoveryManager.recover()` loads the legacy `checkpoints` table and replays its state-event allowlist.
- `brain/cycle_runtime.py::CycleRuntime.recover()` loads `runtime_checkpoints`, invokes `verify_operation_journal()`, validates durable evidence and reconstructs state/scheduler owners.
- `brain/recovery_audit.py::audit_recovery_path()` defaults to `RecoveryManager()`, not the current runtime recovery validator.
- The readers consume different checkpoint tables and do not cross-validate their candidate payloads/anchors.

**Policy impact:** no caller should decide recovery readiness using a legacy-only candidate after the canonical verifier exists. Legacy compatibility must delegate to the same validator and policy; it must not remain a second authority.

### C05-SRC-02 — RecoveryAudit omits operation-table and evidence-journal integrity

`audit_recovery_path()` composes:
1. `RecoveryManager.recover()`;
2. `inspect_journal_result_commits()`;
3. `audit_cycle_integrity()` and `reconcile_cycle_snapshot()`.

It does not call `verify_operation_journal()`, does not inspect the operations table against operation markers, and does not reconcile `evidence_records` with `evidence_recorded/evidence_updated` history.

The existing `tests/test_recovery_audit.py` uses a fake store and fake manager; the clean-path fixture has no operation-table or evidence-journal API. It tests composition and input immutability, not the complete durable integrity boundary.

**Policy impact:** a report may omit a durable-record discrepancy. The current field name `ready_for_operator_review` must not be interpreted as clean recovery or resume authorization. Canonical inspection must fail closed if a required verifier/capability/report is absent or malformed.

### C05-SRC-03 — operation request identity and marker payload are not bound to the operation row

`verify_operation_journal()` checks operation IDs, marker counts, required marker sequence positions and selected state/sequence contradictions. It does not:
- recompute `request_hash(kind, request)` and compare it with the stored row;
- compare `kind` and `request_hash` in `operation_prepared` with the row;
- compare `kind` in applied/committed/aborted marker payloads with the row;
- bind the stored `result` payload to an applied/commit marker digest;
- validate every serialized request/result field before classification.

**Policy impact:** the event chain authenticates event content, but not independently mutable operation-row content that the verifier never compares. Because `CycleRuntime.recover()` uses row result fields such as revision and `needs_reconciliation` to decide whether an APPLIED operation is eligible for bookkeeping finalization, this binding is part of the trust boundary.

### C05-SRC-04 — result-commit compensation is ignored by downstream readers

`result_ingestion.py` writes `result_commit_aborted` with `compensation_succeeded`. The current ingestion test suite proves that receipt rollback success and failure can occur, but its direct unit tests do not pass a journal bridge and therefore do not test downstream interpretation of the flag.

Both `RecoveryManager.recover()` and `journal_integrity._envelope_issues()` close an aborted result-commit attempt without requiring strict boolean `compensation_succeeded is True`. The flag's explicit failure outcome is therefore not preserved by those readers.

### C05-SRC-05 — result-commit inspectors disagree on retry after abort

- `journal_integrity._envelope_issues()` removes an aborted attempt from the active set and permits another prepare for the same task unless a prior commit occurred.
- `journal_commit_inspector.inspect_journal_result_commits()` adds every terminal marker, including abort, to a permanent terminal set. It rejects a subsequent prepare even after a successful compensation.

The existing retry-after-abort test exercises `verify_operation_journal()`; it does not assert parity with `inspect_journal_result_commits()` or `RecoveryManager`.

**Required common rule (superseded by the independent review):** a standalone `compensation_succeeded is True`, including a historical strict boolean, is insufficient. Only a versioned per-owner compensation record bound to the outer operation/request/result identity can establish `COMPENSATED_ABORT`; legacy booleans, missing owner coverage or unverifiable snapshots remain `UNRESOLVED_ABORT`. False, missing, null, string or malformed values remain unresolved. A committed result is terminal and cannot be retried.

### C05-SRC-06 — legacy RecoveryManager performs only shallow envelope accounting

The legacy reader stores open envelope IDs in a dictionary. It does not validate prepare/terminal state transitions, duplicate prepares, or terminal-without-prepare semantics for the general operation envelope. A terminal marker can remove a key without proving a matching, valid prepare. The result-commit inspector catches some result-envelope sequence defects, but the legacy reader itself does not, and RecoveryAudit does not compose the operation-table verifier.

**Policy impact:** legacy candidate reconstruction must not be treated as an integrity audit. It should become a compatibility adapter over canonical findings, not an independent classifier.

### C05-SRC-07 — evidence writes are atomic, but evidence reads do not replay journal history

Positive: `_append_evidence_tx()` writes the evidence row and its `evidence_recorded/evidence_updated` marker in the same SQLite transaction. Updates carry `previous_checksum`, new `checksum`, and status transition fields.

Gap: `load_evidence()` validates strict JSON, row identity and the checksum stored beside the row. It does not verify:
- exactly one initial `evidence_recorded` marker for each row;
- `recorded_seq` equals that marker's sequence;
- initial marker checksum equals the initial row checksum;
- ordered update markers form a continuous `previous_checksum → checksum` chain;
- status_from/status_to match the prior and next payloads and allowed transition policy;
- final marker checksum/status match the current row;
- no orphan, duplicate or missing marker exists.

A coordinated row payload+checksum edit that leaves the journal unchanged is not detected by the row-local checksum check.

### C05-SRC-08 — legacy and runtime checkpoint readers are not parity-checked

Positive: the current default writer stores evidence, legacy checkpoint, and runtime checkpoint inside one SQLite transaction. The runtime checkpoint has a checksum and generation CAS.

Gap: the legacy reader validates its event anchor but not the legacy payload itself; the runtime reader validates payload checksum and same-cycle anchor sequence but does not compare the legacy row. The two readers can therefore produce different candidates after table corruption, manual repair, or a writer using `legacy_checkpoint=False`.

**Policy impact:** during migration, either cross-check both formats or stop using the legacy format. After migration, there must be one canonical checkpoint representation.

### C05-SRC-09 — runtime checkpoint anchor does not bind the anchor event hash

The runtime checkpoint checksum covers `journal_seq` and payload, and the loader checks that the referenced sequence exists and belongs to the same cycle. Unlike the legacy checkpoint row, the runtime checkpoint row does not store the corresponding `event_hash` for direct comparison.

This is a row-to-journal binding gap for accidental/partial corruption. It is not a cryptographic defense against a writer who can modify SQLite and recompute all unkeyed hashes/checksums; the local database has no keyed authenticity layer.

### C05-SRC-10 — malformed result status is coerced into FAILED

`result_commit_inspector.inspect_result_commit()` derives expected scheduler status using `str(receipt.get("status", "")).casefold()`. Missing, non-string, or unknown status values become ordinary failure. `CycleRuntime._validate_snapshot()` uses the same coercion pattern.

A malformed receipt can therefore agree with a FAILED scheduler record instead of producing an explicit malformed/unknown-status finding. Recovery must validate the serialized record independently of normal `AgentResult` construction.

### C05-SRC-11 — malformed dispatch fields can escape as validator exceptions

`CycleRuntime._validate_snapshot()` performs set membership/lookups for serialized dispatch `task_id` and `status` before fully validating their types. Unhashable values such as list/dict can raise `TypeError`. The validator is called outside a complete fail-closed exception boundary in `CycleRuntime.recover()`.

The required outcome is a typed malformed-data finding and a non-clean recovery report, not an uncaught exception.

### C05-SRC-12 — recovery protocol can emit multiple decide steps

`recovery_protocol.STEPS` declares each protocol step name exactly once. `CycleRuntime.recover()` emits `decide/FINALIZED` inside the loop over APPLIED finalization candidates. Two or more candidates can therefore emit duplicate `decide` entries. Existing tests cover one candidate, not multiple candidates.

### C05-SRC-13 — RecoveryAudit does not bind supplied snapshots to the requested cycle/candidate

`audit_recovery_path(state_snapshot, scheduler_snapshot, journal_store, cycle_id=...)` uses `cycle_id` for the journal candidate but does not explicitly verify that the supplied `state_snapshot.checkpoint.cycle_id` equals it or that the supplied state snapshot is the same checkpoint/revision represented by the recovery candidate. The tests' synthetic snapshots omit cycle identity entirely.

**Policy impact:** the report must bind every input to one cycle ID, checkpoint generation/revision and journal anchor before combining findings. Otherwise diagnostics from different snapshots can be accidentally composed.

### C05-SRC-14 — result receipt and scheduler success are execution bookkeeping, not claim truth

`ingest_agent_result()` explicitly documents that scheduler success reflects protocol execution status, not truth/claim verification. `result_commit_inspector` only compares receipt-derived execution status with scheduler terminal status.

**Policy impact:** no recovery state, receipt, scheduler status, operation commit or operator acknowledgement may promote a claim to supported truth. Claim truth requires independent evidence validation and provenance.

## 4. Positive properties confirmed

- Operation prepare/apply/commit/abort marker and operation-row updates are paired transactionally.
- Evidence marker and evidence-row updates are paired transactionally.
- The current default runtime writer writes evidence, legacy checkpoint and runtime checkpoint in one transaction.
- SQLite is configured for WAL and `synchronous=FULL`; source comments correctly avoid claiming hardware/power-loss guarantees.
- The legacy reader has an explicit local-state replay allowlist and rejects unknown event types. The inspected recovery readers do not invoke workers, tools, network actions or external side effects.
- Current runtime recovery can finalize an already-APPLIED operation as bookkeeping when its checks pass. This does not establish that an external action occurred.
- Full test baseline currently passes: GitHub Actions run 3, 672 passed in 13.65s. This is regression evidence for existing tests, not coverage of all findings above.

## 5. Policy decisions required before implementation

1. **One validator, one policy engine.** Do not patch RecoveryManager and CycleRuntime independently. Define a canonical read-only inspection engine and make all entry points delegate to it.
2. **Inspection is not mutation.** `inspect_cycle` and `preview_resolution` must be read-only. Confirmed decisions go through a separate transaction boundary.
3. **No external replay.** No recovery path may call workers/tools/network actions or automatically retry external work.
4. **No inferred external truth.** Local operation/receipt/scheduler records describe local bookkeeping only.
5. **Strict compensation semantics.** An aborted result attempt is retryable only with strict `compensation_succeeded is True`; otherwise it remains unresolved.
6. **Evidence history is journal-bound.** The evidence table is a materialized view; the append-only journal must validate its provenance chain.
7. **Checkpoint migration is explicit.** Runtime checkpoint becomes canonical; legacy checkpoint is cross-checked while compatibility remains, then retired only after adapter coverage.
8. **Malformed data fails closed.** Missing/unknown schema, wrong types, malformed status, unknown event, duplicate keys, checksum mismatch or incomplete bounded scan cannot produce CLEAN.
9. **One terminal protocol step.** Aggregate all bookkeeping outcomes before emitting a single `decide` step.
10. **Audit inputs share identity.** Candidate, state snapshot, scheduler snapshot, evidence, cycle ID, generation and journal head must be bound to the same durable view.
11. **Unkeyed hashes have a limited threat model.** They detect inconsistency/accidental corruption, not a malicious actor with write access to SQLite who can recompute all hashes.
12. **Bounded work.** If the journal/event/evidence scan exceeds configured limits, return INCOMPLETE; never silently truncate and report CLEAN.

## 6. C05 implementation gate

No runtime code changes in this audit. Before implementation:
- freeze the finding taxonomy and resolution policy matrix;
- freeze the typed inspection/proposal/confirmation contracts;
- specify the one shared operation/result-commit/evidence/checkpoint validators;
- map each current reader to the canonical engine and define a compatibility/deprecation path;
- add adversarial tests for every source finding;
- preserve the 672-test baseline and run the complete suite after each implementation slice.

## 7. References

- [Mission 5 design baseline](ACA2_MISSION_5_OPERATOR_RECONCILIATION_DESIGN_2026-12-02.md)
- [C00 source audit](ACA2_C00_SOURCE_AUDIT_WORKING_REPORT_2026-12-02.md)
- [C00 branch-specific review packet](ACA2_C00_RECOVERY_SOURCE_PACKET_FOR_EXTERNAL_REVIEW_2026-12-03.md)
- [C05 recovery integrity contract](ACA2_C05_RECOVERY_INTEGRITY_CONTRACT_2026-12-03.md) — proposed contract, not implemented.


### C05-SRC-15 — compensation flag does not prove every mutated owner was restored

In `ingest_agent_result()`, the result receipt and dispatch record are written to cycle state before `scheduler.finish()`. If `scheduler.finish()` raises, the exception path attempts to restore the prior cycle-state receipt/dispatch list. It does not snapshot, restore or compare the scheduler state after the failed `finish()` call. The event's `compensation_succeeded` value is derived from whether the reason string contains the word `succeeded`, which currently describes receipt rollback only.

`AgentScheduler.finish()` mutates the task status/outcome before calling `_refresh_blocked()`. If an exception occurs after that mutation, the state receipt may be rolled back while the scheduler remains terminal; the code can still emit `compensation_succeeded=True`. The current compensation test monkeypatches `finish()` to raise before any scheduler mutation, so it does not exercise a post-mutation exception.

**Required policy:** compensation is successful only if every local owner touched by the operation is proven restored to its pre-operation state. Record per-owner outcomes or compare the post-failure scheduler snapshot with the pre-call snapshot. If scheduler state differs or cannot be read, aggregate compensation must be false/unresolved. Never derive a machine flag from human-readable reason text.

### C05-SRC-16 — result-commit envelope is not linked to the enclosing durable operation

`CycleRuntime.ingest_result()` constructs a full `_result_request(result)` and passes it to `_run(op_id, "ingest_result", request, ...)`; the outer operation row therefore persists the result request. Inside `ingest_agent_result()`, however, `result_commit_prepared/committed/aborted` events contain task/agent/status fields but no enclosing `op_id`, operation request hash or result digest.

The two protocols are consequently not explicitly cross-bound. A canonical verifier cannot currently prove that a particular result-commit envelope belongs to the matching `ingest_result` operation row and its persisted result request.

**Required policy:** include `op_id` and canonical request/result digest references in the result-commit envelope; verify that task_id/agent_id/result digest match the operation row's request. The full result request should remain in the local operation row (or another durable local payload store); do not duplicate sensitive result text into journal markers if a digest/reference is sufficient.

**Retry clarification:** after a validated compensated abort, the only retry that may be considered is local re-ingestion of the same durable validated result request. It must not rerun the worker or any external action. If the durable result request cannot be recovered and verified, the case remains unresolved; no worker replay is allowed.


### C05-SRC-17 — outer operation and inner result-commit state machines are not cross-validated

`CycleRuntime.ingest_result()` wraps `ingest_agent_result()` in the general `_run()` operation protocol. The outer `operations` row stores the full `_result_request(result)`. The inner result-commit journal uses a separate task/agent envelope and does not include the outer `op_id` or request/result digest.

When ingestion is rejected but the receipt rollback succeeds, the inner result-commit envelope is ABORTED while the outer `_run()` can still commit its operation row: the returned payload has `accepted=False` but `needs_reconciliation=False`, so `commit_if` permits the outer operation to become COMMITTED. This can be a valid completed/rejected command, but the current independent inspectors do not bind the two protocols or validate their expected combination.

**Required policy:** define COMMITTED as “the command outcome and local bookkeeping are durably recorded,” not synonymous with business/task success. Bind outer op_id, request hash and result digest to the inner envelope. Enforce a cross-protocol matrix: accepted result requires a committed result envelope; rejected-but-fully-compensated result may have a compensated-abort envelope and a committed outer command record; unresolved partial effect must remain APPLIED/incomplete and cannot be marked committed. Any mismatched combination is a blocker.


### C05-SRC-18 — scheduler partial mutation can be hidden by receipt rollback and checkpoint reconstruction

The source path creates a cross-owner failure window:

1. `AgentScheduler.finish()` changes the task status and outcome before it calls `_refresh_blocked()`.
2. If `finish()` raises after that mutation, `ingest_agent_result()` rolls back only the cycle-state receipt/dispatch fields. It does not restore or compare the scheduler snapshot.
3. The current compensation reason can still say receipt compensation succeeded, and the marker can therefore carry `compensation_succeeded=True`.
4. `CycleRuntime._persist_snapshot()` persists scheduler `max_parallel`, but reconstructs scheduler task state from the cycle checkpoint's dispatch records; it does not persist the live scheduler snapshot as an independent owner record.
5. The outer `_run()` can commit the rejected command when `needs_reconciliation=False`.

Thus a scheduler mutation that occurred before an exception can be absent from the durable checkpoint after the cycle-state receipt is rolled back. The normal direct compensation test monkeypatches `finish()` to raise before mutation, so it does not cover this ordering. This is a source-level failure window; it has not been executed against a local checkout in this pass.

**Required policy:** capture the scheduler snapshot before finish. After any exception, prove that the scheduler is byte-for-byte/logically unchanged or explicitly restore it through a validated, bounded owner API. If it differs or cannot be read/restored, aggregate compensation is false and the outer operation remains unresolved/APPLIED. Never let a state-only rollback produce a compensated-abort marker.


### C05-SRC-19 — legacy compensation booleans cannot be upgraded to proof

The independent review identified a contract-level false-positive: the earlier draft accepted strict boolean true as sufficient for COMPENSATED_ABORT even though the current producer derives it from a reason-string substring and records no per-owner restoration proof. This is not a new independent runtime finding; it is a required policy correction to SRC-04/SRC-15/SRC-16.

**Required policy:** historical boolean markers remain untrusted. A new versioned per-owner compensation record must bind exact outer op_id, task/agent identity, request hash and result digest; enumerate all local owners touched; and provide verifiable pre/post owner state evidence. Missing, legacy, incomplete or unverifiable proof remains UNRESOLVED_ABORT and cannot authorize retry or T29.


### C05-SRC-20 — reason-string parsing controls outer operation finalization

`CycleRuntime.ingest_result()` derives `needs_reconciliation` by searching human-readable `report.reason` for the substrings `integrity review required` or `reconciliation required`, then passes that boolean to `_run(..., commit_if=...)`. This is independent of the compensation-flag parsing defect: a reason string can influence whether the outer operation becomes COMMITTED or remains APPLIED. The state transition must use explicit typed result fields produced by validated owner outcomes, never reason text. A reason containing the substring without the corresponding condition must not block or permit commit; missing typed outcome must fail closed.

### C05-SRC-21 — legacy RecoveryManager shares one dictionary across two identity namespaces

`RecoveryManager.recover()` stores operation envelopes under `op_id` and result-commit envelopes under `task_id` in the same `open_operations` dictionary. A string collision between an operation ID and a task ID can overwrite or remove the other envelope during replay. The canonical validator must use separate typed key spaces (for example, `(envelope_kind, identity)`) and detect duplicates/orphans without cross-family mutation. Add a regression test where `op_id == task_id`.

### C05-SRC-22 — LocalEventStore.verify() authenticates the hash chain but does not validate event vocabulary

`LocalEventStore.verify()` checks sequence continuity, previous-hash linkage and recomputed event hash, then returns true. It does not validate event_type against a registered schema/vocabulary. `RecoveryManager` separately rejects unknown replay event types, but the runtime journal verifier can still observe a hash-valid unknown event unless its canonical validator performs an explicit event-schema pass. A valid hash chain is not sufficient to classify unknown event semantics as safe. The canonical journal validator must reject unknown event types and malformed payload schemas before recovery classification.


### C05-SRC-23 — duplicate-terminal result marker is misclassified by the legacy inspector

In `journal_commit_inspector.inspect_journal_result_commits()`, a terminal marker first checks `task not in active` and emits `TERMINAL_WITHOUT_PREPARE`; only afterward does it check `task in terminal` for `DUPLICATE_TERMINAL`. After the first terminal marker, the task has already been removed from `active`, so a second terminal marker takes the earlier branch and the `DUPLICATE_TERMINAL` branch is unreachable for the ordinary duplicate-terminal sequence.

**Required policy:** the canonical state machine must distinguish (a) duplicate terminal after a previously closed envelope (`DUPLICATE_TERMINAL`) from (b) terminal with no prior prepare (`TERMINAL_WITHOUT_PREPARE`). All compatibility inspectors must return the same canonical code. Add a dedicated duplicate-terminal regression test.


### C05-SRC-24 — AgentScheduler snapshot/restore omits monotonic allocator state

**Classification:** source-level state-coverage gap / potential future-behavior regression. The inspected source establishes the field mismatch; the assignment-ID reissue scenario has not been executed in this audit.

- `AgentScheduler.assign()` increments the monotonic `_counter` and creates `assignment-N` IDs.
- `AgentScheduler.release()` removes the released ID from `_assignment_ids` but deliberately leaves `_counter` unchanged so the ID is never reused.
- `AgentScheduler.snapshot()` serializes task status, assignment identity and outcome, but omits both `_counter` and `_assignment_ids`.
- `AgentScheduler.restore_from_snapshot()` rebuilds `_assignment_ids` from task records and recomputes `_counter` as the maximum suffix among remaining IDs.

Concrete source-derived scenario: assign two tasks, producing assignment-1 and assignment-2; release the second task while the first remains assigned. The live scheduler then has `_counter == 2` but its remaining assignment-ID set contains only assignment-1. A round-trip through the current `snapshot()/restore_from_snapshot()` reconstructs the counter as 1; the next assignment can issue assignment-2 again, violating the documented monotonic-ID behavior.

**C05 consequence:** the existing snapshot/restore pair is insufficient evidence of exact scheduler compensation and must not be used as the proof API. The proposed versioned `compensation_snapshot()/restore_compensation_snapshot()` must include task records, canonical task-spec fingerprint, exact assignment-ID set, exact counter and max_parallel guard; validate and restore atomically; and be verified by a fresh full snapshot digest. The scheduler mutex must cover assign/start/finish/release/cancel/add/remove, dependency_ready/status (which call `_refresh_blocked()`), and both compensation snapshot APIs. The ingestion path must also assert that its referenced BudgetManager remains unchanged; any future budget mutation needs a separate owner proof.

No runtime or test code was changed. No local reproduction or test execution is claimed.


### C05-SRC-25 — CognitiveStateManager mutation surface must be closed under the owner lock

**Classification:** contract/implementation-boundary gap; the current manager has no mutex, so the proposed C05 adapter must explicitly cover its complete public mutation surface.

brain/cognitive_state_manager.py exposes five checkpoint-mutating methods: update_state(), set_step_lists(), set_evidence_ids(), transition() and replace_budget_snapshot(). The state is also observed through status, revision, checkpoint and snapshot(). The current C05 text specifies update_state call receipts for result ingestion and says relevant owner reads/mutations must use the adapter lock, but it does not enumerate the complete manager API. If an adapter locks only update_state(), another caller can execute transition() or one of the other mutators while the compensation proof is being captured, invalidating the before/after snapshot and revision interpretation; an unlocked read can also observe a mixed state.

**Required policy:** one shared cycle_state mutex must cover all five public mutators and all four listed observation APIs, including manager/controller status synchronization. No direct mutation of manager internals is permitted. The ingestion adapter's typed receipts count only its own update_state() calls while that lock is held. Add concurrent lock-coverage tests for every public mutator and read surface; any bypass leaves compensation UNRESOLVED_ABORT.

No runtime or test code was changed. This is a source-surface/contract-completeness finding, not a reproduced concurrent failure.

### C05-SRC-26 — BudgetManager is an independently mutable dependency

**Classification:** contract/implementation-boundary gap; the current BudgetManager has no mutex or encapsulated mutable state.

brain/budget_manager.py exposes consume() and refund() as independent usage mutators; usage is a public mutable BudgetUsage dataclass and limits is a publicly rebindable attribute. remaining(), check() and snapshot() read that state. AgentScheduler.assign() calls BudgetManager.check()/consume(), but callers can also invoke BudgetManager directly without going through the scheduler lock. Therefore a scheduler mutex plus a before/after budget snapshot does not serialize direct budget calls or close the interval between the final comparison and abort-marker append.

**Required policy:** add a dedicated BudgetManager mutex and route remaining(), check(), consume(), refund() and snapshot() through it. Prevent external mutation through returned usage references (make BudgetUsage immutable/private or return defensive copies) and prevent unlocked limits rebinding. During result-ingestion compensation, acquire this lock after the scheduler lock, retain it through abort append, and compare the same BudgetManager object identity plus the complete limits/usage snapshot before and after. The global lock order becomes cycle_state → scheduler → budget → SQLite; no reverse acquisition is permitted. If lock coverage, object identity or snapshot equality cannot be proved, compensation remains UNRESOLVED_ABORT. No budget mutation is allowed in this path; future budget mutation requires a separately proven compensation record.

No runtime or test code was changed. No concurrency exploit was reproduced.


### C05-SRC-27 — Proposed owner mutexes must account for nested lock acquisition

**Classification:** potential implementation deadlock derived from confirmed source call relationships; no mutex implementation or deadlock reproduction exists yet.

The current AgentScheduler call graph contains nested calls that will become re-entrant if each public method independently acquires the proposed scheduler mutex: ready_tasks() calls dependency_ready(), which calls _refresh_blocked(); assign(), finish(), cancel(), dependency_ready() and status() also call _refresh_blocked(). The current BudgetManager.consume() calls check(), so independently locking both methods nests the budget mutex. A plain non-reentrant Lock wrapped around each method can deadlock on these existing paths even in a single thread.

**Required policy:** implement either reentrant owner mutexes or a public-lock/private-locked-helper design that guarantees exactly one acquisition per operation. Preserve the global cross-owner order cycle_state → scheduler → budget → SQLite. Add a bounded-timeout test that exercises ready_tasks(), dependency_ready(), assign(), finish(), cancel(), status() and BudgetManager.consume() with locking enabled; any deadlock fails the C05 gate. This is a design hazard, not a current runtime defect.


### C05-SRC-28 — Scheduler configuration attributes remain directly rebindable

**Classification:** confirmed source-level encapsulation gap in the current scheduler API; no concurrent exploit was run.

`AgentScheduler.__init__()` assigns `max_parallel` and `budget` as public instance attributes. The current methods read these attributes directly (`assign()` checks `max_parallel` and uses `budget`; snapshot restoration validates against `max_parallel`). Unlike TaskSpec and BudgetLimits, these scheduler configuration values are not frozen or exposed through read-only properties. A caller can rebind `scheduler.max_parallel` or replace `scheduler.budget` without acquiring the proposed scheduler mutex. This can invalidate the scheduler slot-configuration guard or swap the BudgetManager object after its identity/snapshot has been captured.

**Required policy:** make `max_parallel` and the BudgetManager binding immutable after construction (private backing fields plus read-only properties), or expose explicit reconfiguration APIs that acquire the scheduler lock and are forbidden while a C05 ingestion/compensation lease is held. C05 itself should not reconfigure either value. T57 must attempt direct assignment/rebinding while the proof lock is held and assert it is rejected or serialized through an authorized locked API; a budget-reference swap must make compensation UNRESOLVED_ABORT. Also assert `task_specs_digest` cannot change without the scheduler lock (TaskSpec itself is already frozen with tuple fields).

No runtime or test code was changed. This is a source/contract boundary gap, not a reproduced race.


### C05-SRC-29 — The outer operation protocol currently writes SQLite before the C05 owner-lock lease

**Classification:** confirmed source ordering gap between the current CycleRuntime wrapper and the proposed lock-order contract.

`CycleRuntime.ingest_result()` calls `_run()` at `brain/cycle_runtime.py:673`. `_run()` writes `operation_prepared` through `store.prepare_operation()` at line 252 before it invokes the mutation callback at line 268. The callback then reaches `ingest_agent_result()`, which appends the inner `result_commit_prepared` marker at `brain/result_ingestion.py:117`, performs owner mutations and appends the inner terminal marker. After the callback returns, `_run()` still writes `operation_applied`, persists the durable checkpoint and commits the outer operation at lines 291–310. If the owner locks are acquired only inside `ingest_agent_result()`/the mutation callback, the outer SQLite prepare already occurred before the locks, violating cycle_state → scheduler → budget → SQLite. Releasing locks when the inner ingestion function returns would also leave the outer checkpoint persistence/commit outside the owner lease.

**Required policy:** acquire the cycle_state, scheduler and budget locks before entering `_run()` and before `prepare_operation()`. Retain the same lease across outer prepare, locked precondition revalidation, inner result prepare, owner mutation/compensation, inner terminal marker, outer apply, checkpoint persistence and outer commit/abort terminal write. All owner snapshots and mutations must remain under the lease. No SQLite transaction may be opened before acquiring the owner/dependency locks, and no owner lock may be acquired while a SQLite transaction is held. T58 tests exact ordering and lock lifetime through both successful outer commit and failed compensation/abort.

No runtime code was changed and no lock-order failure was executed; this is a source-confirmed integration-order gap.

### C05-SRC-30 — Ingestion preconditions need revalidation under the same owner lease

**Classification:** contract gap with a source-confirmed time-of-check/time-of-use window.

`CycleRuntime.ingest_result()` builds the outer operation request and writes `operation_prepared` before its mutation callback inspects the current state/scheduler. `ingest_agent_result()` then reads cycle status, duplicate receipt list, agent descriptor, scheduler assignment and dispatch receipt in separate calls. The current implementation has no shared owner lease, so a concurrent lifecycle/dispatch/result mutation can invalidate an earlier precondition before the receipt is written or scheduler is finished. The C05 contract requires live snapshots but does not yet explicitly state that every eligibility condition is re-evaluated from those exact locked snapshots before mutation.

**Required policy:** under the acquired owner/dependency lease, take the canonical cycle_state, scheduler and budget snapshots; revalidate cycle status, task/assignment/agent identity, RUNNING status, duplicate-result/idempotency state, dispatch-assignment parity, task-spec/config digest and budget identity before appending the inner result-commit prepare or mutating any owner. Do not trust any pre-lock snapshot or preflight result. If any condition changed, write a typed refusal with zero owner mutation; do not silently retry or replay the worker. T59 adds race-injection tests that mutate each precondition immediately before lease acquisition and prove the locked revalidation refuses stale input.

AgentDescriptor and TaskSpec are frozen dataclasses, and AgentRegistry.register() is append-only for an existing ID; no mutable descriptor replacement path was observed. Evidence validation counts remain an informational point-in-time summary only and must not be used as proof of claim truth.

No runtime/test code was changed; no concurrent exploit was run.


### C05-SRC-31 — CycleRuntime performs a direct budget-reference bind during construction

**Classification:** confirmed integration constraint on the proposed scheduler configuration encapsulation.

`CycleRuntime.__init__()` currently checks `scheduler.budget` and, when it is `None` and a runtime-level `budget` was supplied, assigns `scheduler.budget = budget` directly (`brain/cycle_runtime.py:185–191`). The C05-SRC-28 rule correctly forbids unguarded rebinding during a compensation lease, but making the attribute read-only immediately after `AgentScheduler.__init__()` would break this existing supported initialization path.

**Required policy:** replace direct assignment with an explicit one-time `AgentScheduler.bind_budget_once(budget)` API (under the scheduler lock), permitted only before task registration/assignment and before any runtime operation/lease. It must reject a second bind, reject replacement of a non-identical existing budget, and expose the bound object through a read-only property. `CycleRuntime.__init__()` may call this one-time initializer only when scheduler.budget is None; if a different object is already bound, construction continues to fail as today. After binding, the reference is immutable. T60 tests both the supported one-time initialization and all forbidden later swaps.

No runtime code was changed. This is a source-confirmed compatibility requirement for the proposed fix, not a current race.


### C05-SRC-32 — Runtime snapshot calls re-enter owner locks during the outer operation lease

**Classification:** potential self-deadlock in the proposed locking design; nested source call paths are confirmed, but no mutex implementation/deadlock has been run.

When C05 acquires owner locks before `CycleRuntime._run()`, the existing outer operation still calls owner APIs while that lease is held: `CycleRuntime.cycle_id` and `_persist_snapshot()` call `state.snapshot()`, `_run()` reads `state.revision`, `_persist_snapshot()` calls `budget.snapshot()`, and runtime persistence reads scheduler configuration/snapshot data. The ingestion callback also calls state/scheduler snapshots and properties under the same lease. If each public owner API acquires a plain non-reentrant lock, these legitimate nested reads deadlock even if the scheduler and BudgetManager method-to-method paths are corrected.

**Required policy:** the lock implementation must support the complete runtime call graph under a held lease. Use reentrant locks or locked internal helpers consistently for cycle_state snapshot/status/revision/checkpoint, scheduler snapshot/configuration/compensation_snapshot and BudgetManager snapshot. T56 must run a real `CycleRuntime.ingest_result()` success and compensation path while the lease is held, with bounded timeouts, including `_persist_snapshot()` and outer commit/abort. This is a potential implementation deadlock, not a current runtime defect.


### C05-SRC-33 — CycleRuntime owner/store references are publicly rebindable

**Classification:** confirmed source-level ownership-binding gap in the current runtime wrapper.

`CycleRuntime.__init__()` stores its core collaborators as public instance attributes: `state`, `scheduler`, `store`, `journal`, `budget`, `evidence`, `validator`, `agents` and `coordinators` (`brain/cycle_runtime.py:172–179`). Later `_run()`, `_persist_snapshot()` and `ingest_result()` repeatedly dereference these attributes. A C05 lease acquired from `runtime.state`/`runtime.scheduler` does not protect the operation if another caller can rebind `runtime.state`, `runtime.scheduler`, `runtime.store`, `runtime.journal` or `runtime.budget` while the lease is active. The runtime can then mutate or persist through an object whose lock/identity was never included in the proof. In addition, if a scheduler is constructed with a BudgetManager but `CycleRuntime` receives `budget=None`, `self.budget` remains None while `scheduler.budget` is populated; checkpoint persistence omits the budget snapshot despite the scheduler owning one.

**Required policy:** make all C05-relevant runtime collaborators read-only after construction (private backing fields plus read-only properties): state, scheduler, store, journal, budget, evidence, validator, agents and coordinators. At construction, resolve one canonical budget reference: if runtime budget is supplied, bind it once to an empty scheduler; if scheduler already has a budget and runtime budget is omitted, set runtime's canonical budget reference to that same object; if both differ, reject. Capture and assert identity of state, scheduler, store, journal and budget across the complete outer lease. Any reference replacement or identity mismatch invalidates the operation/proof and must be impossible through public API. T61 tests attempted rebinding while a lease is active and both constructor budget-sharing paths.

No runtime code was changed. This is a confirmed public attribute surface and a contract gap; no concurrent exploit was run.


### C05-SRC-34 — process-local owner locks do not exclude a second runtime process

**Classification:** confirmed gap in the proposed lock boundary; the competing-process failure mode is not yet reproduced.

LocalEventStore.__init__() opens a new SQLite connection for each store instance. CycleRuntime.__init__() accepts independently constructed state, scheduler and store objects and currently has no process-wide ownership lease. The proposed cycle_state, scheduler and budget mutexes are attached to in-memory owner objects; separate processes construct separate objects and therefore separate mutexes. SQLite serializes individual write transactions, but the current _run() protocol commits the outer prepare, owner mutation, apply/checkpoint persistence and terminal marker at separate boundaries. A SQLite write lock does not serialize the in-memory owner mutations performed between those boundaries.

The checkpoint generation CAS is a valuable stale-write guard, but it is not a process ownership lease: it may reject a later stale persistence after that runtime has already mutated its own in-memory owners. The C05 contract currently specifies same-process owner mutexes and same-database proposal idempotency, but does not explicitly exclude or serialize two independent CycleRuntime instances in separate processes against the same SQLite file.

**Required policy:** define and enforce one active runtime owner per canonical database/cycle across processes, or explicitly reject a second runtime before it can write an outer operation_prepared marker or mutate any owner. The lease must be local-only, automatically released on process termination, and acquired before the owner-lock order. The lease is acquired during successful CycleRuntime construction, before scheduler budget binding or any owner/SQLite mutation, and is held for that runtime object's active lifetime until an explicit idempotent close() or context-manager exit. Closing permanently disables further mutation through that runtime. Do not rely on garbage-collection finalizers to release it; process termination must release the OS-level lock automatically. A process-local registry must also reject a second runtime object for the same canonical database/cycle in the same process; an OS file lock alone is not assumed to provide same-process exclusion. The lock identity is derived from the canonical database path plus cycle_id, and lock-file contents/PID text are metadata only, never ownership proof. If construction cannot acquire the lease, it raises a typed ownership-busy error before binding budget, writing SQLite or mutating owners. Once a successor has acquired the lease, if a durable checkpoint exists it must call recover()/canonical reconciliation successfully before any mutation; constructor-provided state is not write authority. The runtime cannot mutate after close(). Extend the global order to process_runtime_lease → cycle_state → scheduler → budget → SQLite; no path may wait for the process lease while holding an owner lock or SQLite transaction.

This is a source/architecture gap, not a claim that two-process corruption was reproduced. T62 is required to exercise two independently constructed runtimes and separate SQLite connections sharing one database, verify fail-closed exclusion before the second outer prepare, verify process-termination release, and require recovery before the successor can mutate.

### C05-SRC-35 — outer runtime can commit a rejected ingestion without an inner envelope

**Classification:** confirmed source-to-contract state-machine mismatch; no external work or concurrent race is required to reach the inconsistent bookkeeping pair.

CycleRuntime.ingest_result() converts every returned IngestionReport into an outer payload containing accepted and derives needs_reconciliation only by searching the human-readable reason for two substrings. Ordinary pre-mutation rejections from ingest_agent_result()—for example a duplicate task result, an unregistered agent, an assignment mismatch or a missing dispatch record—return accepted=False before appending result_commit_prepared. Their reason strings do not contain either reconciliation phrase. The outer _run() therefore applies the payload, persists a checkpoint and commits the enclosing ingest_result operation with accepted=False, while the inner result-commit envelope is absent.

This creates the exact forbidden pair COMMITTED (accepted=False) × absent. Contract §8.3 classifies that pair as RECOVERY_REFUSED; §6.3 also forbids it from contributing to cycle-level CLEAN. This is separate from the already-recorded reason-string classification issue (C05-SRC-20): even if that heuristic were replaced, the adapter still needs an explicit policy for a typed refusal that occurs before the inner protocol is opened.

**Required policy:** make the runtime adapter's outcome classification typed and consistent with the canonical outer × inner matrix. A pre-inner-prepare refusal must never be emitted as a clean committed rejected command without the required inner outcome proof. Preserve zero-owner-mutation behavior for these refusals; do not infer compensation or task success. T28 must exercise the actual CycleRuntime adapter, not only the pure matrix validator, for duplicate-result, unregistered-agent, assignment/dispatch mismatch and missing-dispatch refusals, and verify that the resulting durable records are never classified CLEAN.

No runtime or test code was changed. The source path is established by inspection; no test reproduction has been run for this finding.


### C05-SRC-36 — T62 runtime-lifetime lease has no existing caller/test lifecycle migration plan

**Classification:** confirmed integration/test-plan gap for the proposed C05 design; not a current runtime defect because the lease and `close()` do not yet exist.

The current `CycleRuntime` constructor has no corresponding `close()`, `__enter__` or `__exit__` lifecycle API (see `brain/cycle_runtime.py`, class constructor and end-to-end runtime surface). Existing shared test construction is not lease-safe as written: `tests/runtime_harness.py::build_runtime()` returns a runtime without a teardown hook and exposes only the store for cleanup; `tests/test_cycle_runtime.py::test_corrupted_runtime_checkpoint_is_rejected` closes the original store and then constructs a second runtime for the same cycle/database; `tests/test_runtime_durability.py::test_a_runtime_must_recover_before_it_may_overwrite` constructs a bystander and then a reporter for the same database/cycle while the bystander remains live. The process-crash test helper `tests/test_runtime_multiprocess.py::recover()` also returns a runtime whose lifecycle is not explicitly closed by the helper.

Under T62's required process-local registry, these existing patterns would retain the first lease and make later same-process runtime construction fail, or leak lease registrations between tests. Closing only `LocalEventStore` is not equivalent to closing the runtime lease; the runtime receives caller-owned stores and must not silently take over their lifecycle.

**Required policy:** add explicit idempotent `CycleRuntime.close()` and context-manager support that release only the runtime lease, not caller-owned collaborators. Reject new mutations/recovery-with-finalization once close begins; do not use GC finalizers. Serialize close against in-flight protected operations so the OS lock cannot be released before their outer terminal marker. If construction acquires a lease and a later constructor step fails, release the lease before propagating the exception. Migrate every production/test constructor callsite: shared fixtures need deterministic teardown; same-cycle successor tests must close the prior runtime before constructing the successor; subprocess helpers must close on normal exit while abrupt-process tests deliberately terminate without cleanup. T62 must include exception-safe construction, close-during-operation, repeated close, post-close mutation/recovery rejection and proof that store ownership remains with the caller.

No runtime code was changed and no lease test was run. This is a required compatibility/migration condition before T62 can be considered implementable.


### C05-SRC-37 — the store does not expose a canonical database identity required by T62

**Classification:** confirmed source/API gap against the proposed process-lease contract.

`LocalEventStore.__init__(path)` accepts any non-empty string and immediately calls `sqlite3.connect(path)`; it does not retain or expose an immutable canonical database identity. The runtime lease, however, must derive one lock identity from the actual database plus `cycle_id`, normalize relative/absolute and symlink aliases, and fail closed when ownership identity is uncertain. The accepted path `:memory:` has no shared file identity and cannot provide cross-process exclusion for independently opened stores. Relying on a caller-supplied raw path string would allow equivalent path aliases to obtain different lock keys; reaching into the private `store._db` from CycleRuntime to query SQLite's database list would couple the runtime to a private connection detail and still leave alias/hard-link semantics unspecified.

**Resolved design policy (implementation still pending):** add a read-only, immutable `LocalEventStore.database_identity` for the opened main database. Resolve the supplied path strictly after SQLite has created/opened the file, capture the canonical real path plus `(st_dev, st_ino)`, and use the filesystem identity—not the spelling of the path—as the authoritative lock key together with `cycle_id`. Relative/absolute and symlink aliases therefore converge; hard-link aliases are intentionally treated as the same database because they share `(st_dev, st_ino)`. The per-database/cycle lock-file name is derived from a stable digest of that identity; lock-file contents remain metadata only. Revalidate that the canonical path still resolves to the captured filesystem identity before every protected runtime operation and recovery/finalization; if the path is replaced, disappears or identity cannot be established, fail closed before cycle mutation. `:memory:` and unnamed databases are unsupported for the cross-process CycleRuntime mode; do not silently downgrade the guarantee. The runtime must retain the captured identity for its lifetime. T62 must prove relative/absolute, symlink and hard-link aliases converge to one lease, path replacement is rejected, and in-memory/unsupported identities fail before budget binding or cycle writes.

No runtime code was changed and no lock implementation was run.

### C05-SRC-38 — the absolute “before any SQLite write” lease boundary conflicts with store bootstrap

**Classification:** confirmed contract/source boundary ambiguity; not a current data-integrity defect.

The contract currently says the CycleRuntime lease must be acquired before “any SQLite write”. But callers must first construct `LocalEventStore(path)` and pass it into `CycleRuntime`. `LocalEventStore.__init__()` opens the connection, changes journal/synchronous PRAGMAs and executes `CREATE TABLE/INDEX IF NOT EXISTS` statements before the runtime exists and can acquire its lease. The proposed T62 constructor ordering cannot satisfy the literal wording with the current API.

**Required policy:** define the protected boundary precisely as before the first cycle-scoped runtime mutation/write (operation prepare, owner state, checkpoint, evidence or journal event), while treating idempotent database/schema bootstrap as a separate connection-initialization phase protected by SQLite's own serialization. If the intended guarantee truly includes schema bootstrap, introduce a factory/open sequence that acquires an appropriate database-level initialization lock before LocalEventStore performs DDL; do not claim CycleRuntime's later lease already protected those writes. T58/T62 must distinguish bootstrap PRAGMAs/DDL from cycle-scoped writes and assert the runtime lease precedes the latter.

No runtime or test code was changed.


### C05-SRC-39 — successful recover() grants write authority without adopting its reconstructed owners

**Classification:** confirmed source defect in the current runtime's recovery/write-authority handoff; no adversarial execution was performed in this review.

CycleRuntime.recover() reconstructs restored_state, restored_scheduler, evidence and budget from the durable checkpoint and returns them in RuntimeRecoveryReport. It does not replace or otherwise synchronize the live runtime's self.state, self.scheduler, self.evidence or self.budget with those reconstructed owners. It also leaves self.validator untouched; EvidenceValidator stores its own EvidenceStore reference in validator.store, so adopting a new restored evidence owner without rebuilding/rebinding the validator would still validate against the old evidence store. On a clean recovery it nevertheless sets self._generation = loaded["generation"] (near the end of recover()). _require_write_authority() then treats non-None _generation as sufficient, and _run() mutates the constructor-supplied live objects while _persist_snapshot() persists self.state.snapshot()/the live collaborators.

The existing regression test tests/test_runtime_durability.py::test_a_runtime_must_recover_before_it_may_overwrite constructs a successor with a fresh CognitiveStateManager, calls reporter.recover(), and asserts only that the durable generation is 1. It does not perform the next mutation or assert that the runtime's live owners now match report.restored_state/report.restored_scheduler. The current comment says the instance may write after recovery, but the code has only learned the generation; it has not adopted the recovered state. A subsequent allowed mutation can therefore persist the stale constructor-provided state/scheduler over the checkpoint it just recovered, potentially dropping durable task/assignment/evidence/budget state.

**Required policy:** write authority must be bound to the exact canonical owner graph that passed recovery. Do not set _generation as write authority while the runtime still references constructor-provided stale owners. Either (a) provide a lease-owning open/resume factory that acquires the process lease, reconstructs and validates the canonical owners, then constructs the writable runtime from those exact objects; or (b) atomically adopt the recovered owners under the process lease before exposing write authority, while preserving T61's identity guarantees for the post-recovery runtime. If the current runtime cannot prove owner adoption, remain read-only and require a new runtime constructed with the restored graph. A report-only recovery result must never authorize writes through stale collaborators.

**Required test:** extend T62 and tests/test_runtime_durability.py: seed a nontrivial durable cycle (tasks, dispatch/assignment, evidence and budget), construct a successor with deliberately stale constructor owners, recover, then perform a mutation through the supported resume path. Assert the resulting checkpoint preserves every recovered owner field and advances generation without reverting to stale state. Also assert that direct mutation through a report-only, non-adopted runtime remains refused.

No runtime or test code was changed; the issue is established by source/control-flow inspection, not a claimed test reproduction.


### C05-SRC-40 — test/implementation order does not establish T62 as a prerequisite for T49/T55/T58

**Classification:** confirmed dependency-order gap in the C05 test implementation plan; not a current runtime defect.

The current plan defines T49 as requiring the T62 runtime-lifetime process lease to already be held before cycle_state → scheduler → budget locks and compensation baseline capture. T55 likewise requires the runtime lease while exercising BudgetManager concurrency and lock order. T58 instruments CycleRuntime.ingest_result() and requires the lease before the outer operation_prepared write, retaining it through the outer terminal marker. However, the plan's numbered implementation order does not explicitly implement and validate T62's lease primitive/lifecycle before those tests; T62 appears as the final matrix case and the sequence only generally says to migrate lifecycle callsites before the full suite. A literal execution of the plan can therefore reach T49/T55/T58 without the prerequisite lease, or defer the lease until after tests that cannot pass without it.

**Required correction:** split T62 into a foundational implementation slice: canonical database identity, process-local registry, OS lock, fail-closed construction, exception-safe acquisition, close/context-manager lifecycle, post-close refusal and caller/test migration. Implement and validate that slice before enabling T49, T55 and T58. Then add the complete two-process/process-death/successor-recovery T62 matrix as the cross-process acceptance gate. The test plan must state this dependency explicitly; T62 is foundational even though its final acceptance matrix is numbered last.

No runtime or test code was changed.


### C05-SRC-41 — CycleRuntime does not bind EvidenceValidator to its persisted EvidenceStore

**Classification:** confirmed source-level collaborator identity gap.

CycleRuntime.__init__() independently accepts `evidence` and `validator` and stores both without checking that `validator.store is evidence`. EvidenceValidator.__init__() retains its own public `store` reference. During `CycleRuntime.ingest_result()`, the validator reads evidence through `self.validator.validate_result()`, while `_persist_snapshot()` serializes `self.evidence.snapshot()` and the recovery path reconstructs from the persisted evidence rows. If the two stores differ, ingestion can classify references against one evidence database while the runtime checkpoints another. A later successful recovery cannot make that split trustworthy; T61's read-only `CycleRuntime.validator` reference alone does not prevent mutation of `validator.store`.

**Required policy:** if a validator is supplied, require a non-None runtime EvidenceStore and exact object identity `validator.store is evidence`; reject a missing or mismatched evidence owner before any budget binding or mutation. Make `EvidenceValidator.store` read-only/identity-stable for the runtime lifetime. If recovery adopts a reconstructed EvidenceStore, it must also rebuild/adopt the validator bound to that exact store before granting write authority. Extend T61 with validator-without-evidence, constructor mismatch, nested validator.store rebinding and post-recovery adoption assertions; zero writes are permitted on mismatch.

No runtime or test code was changed.
