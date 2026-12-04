# ACA 2.0 — C05 Independent Review Reconciliation

Date: 2026-12-03  
Branch: `brain-v2`  
Status: **CONTRACT REVISION IN PROGRESS — NOT FROZEN; NO RUNTIME IMPLEMENTATION**  
Reviewer: Grok (independent adversarial review supplied by project owner)  
Reviewed target reported by reviewer: `d3fb855910cfc1da80188ae08186e8c3f0504ca3`

## 1. Review verdict

Grok returned **ACCEPT WITH CONDITIONS**. The report states that the review targeted `brain-v2`, that runtime and tests were unchanged relative to the cited baseline snapshot, and that pytest was not run by the reviewer. The reported 672-pass result is therefore GitHub Actions evidence cited by the packet, not a local test execution by Grok.

The review accepts the trust-boundary direction and confirms most source findings, while identifying contract contradictions and missing adversarial cases. This reconciliation treats all seven follow-up conditions as blocking until the corrected contract/test plan is independently reviewed. It does not claim that every reported source scenario was independently reproduced in this pass.

## 2. Blocking contract corrections

| Review condition | Required contract decision | Status |
|---|---|---|
| Historical strict boolean compensation flag can create false COMPENSATED_ABORT | Standalone boolean is never sufficient. Require proof_version=1 with exact cycle_state and scheduler owner entries, canonical before/after snapshot digests, revision checks and outer op/request/result binding | Corrected in contract §7.2/§8.3; T42 added |
| Outer and inner operation protocols need a complete state-pair policy | Matrix applies only to kind=ingest_result; non-ingest result envelopes are mismatches; APPLIED×COMMITTED requires accepted is strict True | Corrected in contract §7.2/§8.3; T43–T44 added |
| C05 could promote external outcome | C05 always returns external_outcome_status=UNKNOWN; independent verifier is outside this contract | Corrected in §§6.1, 8.3, 11, 19; T45 added |
| Automatic finalization did not repeat snapshot barrier | Internal finalizer uses BEGIN IMMEDIATE and rechecks generation/revision/journal head, kind/state, accepted flag and owners before writing | Corrected in §§1, 12, 16; T46 added |
| Expiry clock was unspecified | One trusted server-side UTC timestamp; client time informational; server_now >= expires_at is stale | Corrected in §10; T47 added |
| T05 allowed two outcomes | Orphan/duplicate/terminal-without-prepare/contradictory terminal = RECOVERY_REFUSED + non_resolvable; missing non-terminal marker = REVIEW_REQUIRED | Corrected in §14 and test plan; exact oracle |
| T08/T41 and test ownership drift | T08 exactly DUPLICATE_PREPARE; T41 distinguishes duplicate terminal; T31–T48 assigned to concrete test modules/source owners | Corrected in contract, test plan and reconciliation |
| Digest algorithm was not canonicalized | All validators use the same canonical serialization and LocalEventStore.request_hash implementation | Added as T48 and contract requirement |
| Finding-code policy map was deferred | Complete pre-implementation code → classification/resolution map is required; unmapped codes fail closed | Must be finalized before implementation; see contract §9.1 |

## 3. Additional test cases

The acceptance matrix is extended from T01–T30 to T01–T48. T42–T48 add explicit compensation-owner schema, operation-kind scoping, strict accepted flag, external UNKNOWN boundary, automatic-finalization snapshot CAS, trusted expiry clock and canonical digest parity. New cases cover:
- T31 historical boolean-only compensation marker;
- T32 op_id/task_id key collision across envelope families;
- T33 reason-string substring spoofing for needs_reconciliation/compensation;
- T34 unknown event type with valid hash chain;
- T35 evidence recorded_seq pointing to the wrong event despite valid row-local checksum;
- T36 proposal expiry boundary;
- T37 client write-set tampering;
- T38 idempotency-key reuse across cycles;
- T39 outer ABORTED with absent/PREPARED inner marker after abort-marker append failure;
- T40 close/reopen and scheduler reconstruction after mutation-then-raise, proving reconstruction is not compensation evidence; T41 distinguishes duplicate terminal markers from terminal-without-prepare and requires consistent inspector codes.

T25/T30 must also include database reopen and reconstruction. The test implementation plan requires real temporary SQLite for persistence/recovery claims and zero worker/tool/network callbacks.

## 4. Source findings and confidence discipline

Grok's source classifications are accepted as the current independent review record:
- SRC-01–13 and SRC-15–17 were classified as confirmed source defects;
- SRC-14 was classified as not a defect;
- SRC-15's compensation predicate was confirmed, while the specific post-mutation scheduler-terminal outcome remains a potential risk without injected failure after the mutation point;
- SRC-18 was classified as structurally confirmed, while a false CLEAN after restart remains an unproven end-to-end risk;
- SRC-19 is a contract correction (historical boolean is not per-owner proof), while SRC-20–23 are additional source-level findings recorded during reconciliation, including reason-string finalization parsing, shared legacy envelope-key namespace, unknown event types under a valid hash chain, and the unreachable duplicate-terminal classification branch.

No potential risk is promoted to a reproduced defect merely because the contract adds a test. No test is described as passing until implemented and run. The existing 672-test suite remains a baseline, not coverage of C05 T01–T48.

## 5. Remaining verification before contract freeze

1. Re-read all changed contract sections and verify no stale standalone-boolean language remains in the contract, audit, test plan or review packet.
2. Resolve the canonical code for prepare-after-terminal is fixed as DUPLICATE_PREPARE and must be applied consistently across both inspectors/adapters.
3. Validate every cell in the outer × inner protocol matrix against actual `_run` and `ingest_result` transaction ordering; ambiguous cells remain REVIEW_REQUIRED/RECOVERY_REFUSED.
4. Verify proposal expiry semantics use one trusted clock source and that confirmation computes the write set and post-state classification inside the same transaction.
5. Verify the evidence attachment policy cannot promote external outcome without a separate independent verifier.
6. Verify all T01–T48 have fixtures, expected findings, persistence boundaries and zero-replay assertions.
7. Perform a second source-level pass over SRC-15–18 and the legacy shared-key collision before implementation.
8. Update the external review packet to the exact final commit SHA after all documentation writes.



## 7. Third Grok review — six remaining contract conditions

Grok re-reviewed commit `3cd6ded27636e02cb909cca99dc11bb37f266cec`. It returned **ACCEPT WITH CONDITIONS**. The reviewer reports that six of the previous seven conditions are substantively closed, but identified six remaining specification gaps. No tests were run in that review; the review states that changes after `5c79238` were documentation-only.

| New condition | Contract correction | Test coverage |
|---|---|---|
| Compensation proof could be self-certified in the abort marker | Prepare marker now fixes validator-computed live owner baselines before mutation. Abort cannot introduce its own baseline or supply its own after digest. Validator recomputes after digest from the named live owner API under owner locks and the same `BEGIN IMMEDIATE` transaction. Reopen/reconstruction cannot create proof. Revision delta is explicitly typed: 0 if unchanged, +2 for one mutation plus one rollback write | T42 strengthened; T49 added |
| `ATTACH_EVIDENCE` retained an `unless` escape to KNOWN | Removed the exception. C05 always leaves `external_outcome_status=UNKNOWN`; independent verification is outside C05 and outside this action | T45 remains exact |
| `IN_PROGRESS` could be omitted from cycle aggregate | Added cycle-level aggregate predicate: every operation must be in an explicitly clean terminal state; any open, review, refusal, finalization candidate, unresolved abort, incomplete scan or partial batch blocks CLEAN | T50 added; T17 strengthened |
| Finalizer required `accepted is True` for all kinds | Strict True is required only for `ingest_result`; non-ingest operations require the field to be absent, and absence is normal | T51 added |
| Finding-code map had conflicting defaults/classes | Removed the conflicting secondary fallback; unknown codes default only to `RECOVERY_REFUSED`. `CROSS_PROTOCOL_STATE_MISMATCH` is refusal-only; incomplete pairs use separate review-only codes | T52 added |
| Expiry clock and type were ambiguous | One SQLite timestamp per confirm transaction: `CAST(strftime('%s','now') AS INTEGER)`; expiry is strict non-bool integer UTC epoch seconds; equality is stale | T53 added |

The contract and test plan are updated through T53. This is a document-level reconciliation only: no runtime or test implementation has changed, and no test result is claimed.

## 8. Current implementation gate

C05 remains **not frozen** pending another independent review of the revised contract and T01–T53 plan. In particular, the implementation must not start until the reviewer confirms that the prepare-time baseline is actually bound to the exact live owner snapshots and that the transaction/owner-lock ordering is implementable without a hidden race. The current source still does not implement these proposed proof APIs. `main` remains untouched.

## 6. Implementation gate

C05 remains **design-only**. Do not modify runtime or test code until:
- the contract has no unresolved contradiction;
- the finding-code-to-resolution map is complete;
- all 48 cases have a concrete fixture, exact oracle, concrete test-file ownership and expected fail-closed result;
- independent review has assessed the corrected contract/test plan;
- the owner approves any genuinely ambiguous policy decision.

All work remains on `brain-v2`. The `main` branch is untouched.


### Follow-up consistency correction — T28 code oracle

A post-edit consistency pass found that T28 still described every cross-protocol mismatch as `CROSS_PROTOCOL_STATE_MISMATCH`, which conflicted with the new refusal-only mapping. Contract §8.3/T28 and the test plan now require exact per-cell codes: terminal contradictions use refusal-only `CROSS_PROTOCOL_STATE_MISMATCH`; incomplete but non-contradictory pairs use review-only `OUTER_INNER_STATE_INCOMPLETE` or `MISSING_NONTERMINAL_MARKER`. Removed a duplicate code entry from §9.1 and made the §10 expiry comparison use the explicit UTC epoch-seconds field names. Documentation-only; no tests run.


### Follow-up consistency correction — compensation proof failure classes

A final map/test cross-check separated malformed proof schema from missing or unverifiable compensation evidence. Structurally malformed proof/event data (invalid proof_version/types, extra or unknown owner keys, owner_type mismatch) maps to RECOVERY_REFUSED. A missing prepare-time baseline/owner, false restoration, producer-supplied after digest, wrong snapshot source, digest mismatch, invalid revision transition or reconstructed snapshot remains UNRESOLVED_ABORT / REVIEW_REQUIRED and cannot be retried. T42 now asserts this exact split. The finding-code map has disjoint entries for these classes; no code has two classifications. Documentation-only; no tests run.


### Acceptance-matrix completeness correction — T27 and T49–T53

A final ID-set audit found that T27 was present in the contract but omitted from the detailed test plan, and T49–T53 were in the plan but not yet copied into the contract's formal acceptance matrix. Both documents are now synchronized: the detailed plan includes the durable-prepare crash/reopen T27 fixture, and contract §18 includes T49–T53. Automated document-level ID scan confirms every ID T01–T53 is present in both contract and test plan. This is a documentation consistency check only, not a test execution.


### Final proof-classification parity check

Aligned T42 prose with the closed finding map: malformed proof schema (including invalid snapshot source or typed revision transition) is RECOVERY_REFUSED; absent/unverifiable baseline or live compensation evidence (including false restoration, producer-supplied after digest, digest mismatch, unavailable live API or reconstructed snapshot) is UNRESOLVED_ABORT / REVIEW_REQUIRED. Contract §18 and test plan §5.9 now use the same split.


## 9. Fourth Grok review — owner-specific proof, exact code oracle and server-generated expiry

Grok re-reviewed `brain-v2` at `8e24cffb3c609056f6e46b9d0fe4488c9303cf97`. The report says the documentation snapshot `6fd657f23cf8defd6fe6f65f89cdef8e482a325a` is included in that HEAD, only the review packet changed afterward, the diff from `3cd6ded` outside `docs/` is empty, and tests were not run. Verdict: **ACCEPT WITH CONDITIONS**. The reviewer found three remaining contract gaps: shared 0/+2 revision semantics conflict with the actual owner APIs; finding-code classification/T28 cell mapping still had alternatives; and a client could supply a future but type-valid expiry.

### 9.1 Source verification and owner-specific compensation rule

A fresh read of the branch source confirms:
- `CognitiveStateManager.snapshot()` returns `StateSnapshot(checkpoint, revision)`; each successful `update_state()` increments the runtime revision once. `CycleCheckpoint.revision` is a schema revision, not this runtime counter.
- `AgentScheduler.snapshot()` returns the complete task status/assignment/outcome mapping and has no revision counter. `restore_from_snapshot()` is the existing validated atomic restore API. `finish()` mutates task status/outcome before `_refresh_blocked()`.
- Neither owner exposes the common mutex assumed by the previous contract. A SQLite write lock does not serialize in-memory owner mutations.

The contract now uses a closed owner-specific proof schema. Both owners have before/after content digests; only cycle_state has revision fields. The cycle_state digest excludes the separate runtime revision and includes the checkpoint content. Its only accepted transitions are: no successful forward update_state call and delta 0; or exactly one successful forward update_state plus exactly one successful rollback update_state and delta +2, with exact restored digest and typed call receipts. Scheduler has no revision field: compare the full live snapshot to the prepare baseline; if different, call `restore_from_snapshot(prepare_snapshot)`, then read `snapshot()` again and require exact digest equality. No synthetic scheduler revision is permitted.

The implementation prerequisite is explicit adapter mutex coverage: every relevant read/mutation must use the same per-owner lock, acquired in fixed order cycle_state then scheduler and held from baseline capture through prepare durability, owner mutation/rollback, post-compensation snapshots and abort append. The prepare marker must be committed before owner mutation. The post-compensation snapshots and abort append are performed while both locks remain held and in the same `BEGIN IMMEDIATE` transaction. If a mutator can bypass the shared lock, compensation is unprovable and remains UNRESOLVED_ABORT. These mutexes and proof APIs are proposed implementation work; they do not exist in current runtime.

### 9.2 Exact finding-code and matrix policy

The §9.1 map now has a separate row for `INCOMPLETE_SCAN`; the previous combined “REVIEW_REQUIRED or INCOMPLETE_SCAN” entry is removed. Every registered code has one classification. `MISSING_NONTERMINAL_MARKER` is reserved for T05 only and cannot be emitted by the cross-protocol matrix. The normative §9.1 T28 table assigns one exact code to every outer × inner cell: incomplete matrix cells use only `OUTER_INNER_STATE_INCOMPLETE`; refusal cells use only `CROSS_PROTOCOL_STATE_MISMATCH`, except the dedicated `MALFORMED_ACCEPTED_FLAG` and `DUPLICATE_PREPARE` cases; PREPARED pairs emit `CYCLE_HAS_IN_PROGRESS_OPERATION` at cycle aggregation. T28 rejects alternative codes.

### 9.3 Server-generated expiry

Proposal preview now creates the immutable proposal metadata row and generates `expires_at_utc_epoch_seconds = preview_sqlite_now + SERVER_POLICY_TTL_SECONDS` from one SQLite timestamp in the proposal-store transaction. Client expiry/TTL fields are rejected as `MALFORMED_PROPOSAL_EXPIRY`; they cannot choose or extend the deadline. Confirmation independently obtains one SQLite timestamp inside its `BEGIN IMMEDIATE` transaction and uses `server_now >= expires_at` as stale. T53 tests both issuance and confirmation boundaries.

The detailed plan updates T28, T42, T49, T52 and T53 and maps T49/T53 to the actual source owners/transactions. These are documentation changes only. No runtime or test code changed; no tests were run. C05 remains NOT FROZEN pending independent confirmation that the owner-lock integration is implementable across every mutation path. No owner-specific proof API or mutex is claimed to exist today.


### Lock-order clarification

The owner-lock prerequisite now defines a global acquisition order: acquire owner mutexes in the fixed order cycle_state then scheduler, then acquire SQLite transactions. No code path may hold a SQLite transaction while waiting for either owner mutex. This avoids an owner↔database lock-order inversion in the proposed protocol. It does not claim that these mutexes currently exist; implementation must route every relevant owner mutator through them or leave compensation unresolved.


### Additional source finding — scheduler allocator state is absent from snapshot

A deeper read of AgentScheduler.release() and restore_from_snapshot() exposed a second incompleteness in the previously proposed snapshot/restore proof. release() removes the released assignment ID from _assignment_ids but deliberately leaves the monotonic _counter unchanged. The public snapshot() omits both _assignment_ids and _counter; restore_from_snapshot() recomputes _counter from only the remaining assignment-ID suffixes. Example: assign IDs 1 and 2, release ID 2 while ID 1 remains; restore_from_snapshot(snapshot()) resets the counter to 1, so the next assignment can reuse ID 2. Thus snapshot()/restore_from_snapshot()/snapshot() is not an exact restoration proof for future scheduler behavior.

The contract now requires a versioned compensation_snapshot()/restore_compensation_snapshot() API that captures task records, exact assignment-ID set, monotonic counter and max_parallel guard, validates the complete snapshot, restores atomically and is verified by a fresh full snapshot digest. T49 includes the released-highest-ID fixture. The scheduler lock must also cover dependency_ready/status because both call _refresh_blocked() and can mutate derived task state. This is a source-level state-coverage finding; no runtime reproduction was executed and no source/test code was changed.


### Compensation baseline persistence clarification

The prepare marker must store the full canonical before-snapshot payload for each owner, not merely its digest: cycle_state checkpoint content plus runtime revision, and the complete versioned scheduler compensation snapshot. The in-memory adapter retains the same immutable snapshots for immediate rollback. The abort marker stores validator-observed canonical after-snapshot payloads and validator-computed digests. Recovery after reopen may validate the persisted bytes/digests but may not treat reconstructed owners as live observations or create/repair proof. T42/T49 require these payload bindings and reject producer-supplied after snapshots/digests.


### Scheduler compensation snapshot coverage refinement

The proposed scheduler compensation snapshot also includes a canonical task_specs_digest over immutable TaskSpec fields (task_id, description, dependencies, required_capabilities, priority), alongside task records, assignment IDs, allocator counter and max_parallel. This prevents a snapshot from appearing equal if the scheduler's task graph/configuration differs. The referenced BudgetManager is not mutated by the current ingest_result finish/compensation path; its snapshot must remain unchanged, and any future budget mutation requires a separately owned proof. T49 now tests both boundaries.


## 10. Fifth source pass — close the owner-lock boundary

The next source-level pass re-read the exact current implementations of CognitiveStateManager, AgentScheduler, BudgetManager and ingest_agent_result(). It identified two additional C05 contract-completeness conditions:

1. **C05-SRC-25 — cycle_state lock closure.** The state manager exposes five public mutators (update_state, set_step_lists, set_evidence_ids, transition, replace_budget_snapshot) and four observation surfaces (status, revision, checkpoint, snapshot). The contract previously named update_state receipts but did not enumerate all manager APIs that must share the cycle_state mutex. All nine surfaces must be routed through one lock; direct controller/state mutation is forbidden. T54 adds concurrent bypass tests.
2. **C05-SRC-26 — BudgetManager is an independently mutable dependency.** Its consume and refund methods mutate usage outside the scheduler API; usage is a public mutable dataclass and limits can be rebound. A scheduler mutex plus before/after snapshot comparison is insufficient against a concurrent direct BudgetManager mutation or check/append race. C05 must acquire a dedicated budget mutex after scheduler, route all BudgetManager APIs through it, prevent external mutation/rebinding, and compare the same object identity plus complete limits/usage snapshot while retaining the lock through abort append. Global lock order becomes cycle_state → scheduler → budget → SQLite; no reverse acquisition is permitted. T55 adds direct/concurrent mutation and deadlock tests.

These are source-confirmed API/locking facts and contract gaps, not claims that a C05 implementation exists or that a concurrency exploit was reproduced. No runtime or test source changed; no tests were run. C05 remains NOT FROZEN.


## 11. Nested-lock deadlock condition

C05-SRC-27 records a further implementation hazard: the existing scheduler call graph nests ready_tasks → dependency_ready → _refresh_blocked, while assign/finish/cancel/status also call _refresh_blocked; BudgetManager.consume calls check. Wrapping each method independently with a plain non-reentrant Lock can self-deadlock. The contract now requires reentrant locks or private locked helpers and T56 adds bounded-timeout tests on the real call graph. This is a potential implementation deadlock, not a reproduced current runtime defect. No runtime/test code changed; C05 remains NOT FROZEN.


## 12. Scheduler configuration immutability

C05-SRC-28 records that `AgentScheduler.max_parallel` and `AgentScheduler.budget` are currently public, directly rebindable attributes. The scheduler mutex does not protect direct assignment to either attribute; a caller could change the slot guard or swap the BudgetManager object after its identity has been captured. The contract now requires read-only/immutable scheduler configuration for C05, or explicit lock-aware reconfiguration unavailable during a compensation lease. T57 adds direct assignment, reference-swap and task-spec digest stability tests. No runtime/test source changed; C05 remains NOT FROZEN.


## 13. Outer operation lease and locked preconditions

C05-SRC-29/30 were added after tracing the real `CycleRuntime.ingest_result()` call path:

- `_run()` writes the outer `operation_prepared` record before it invokes the mutation callback. Acquiring owner locks only inside `ingest_agent_result()` is too late and violates the required owner→SQLite lock order. The lease must start before `_run()` and remain held through inner result markers, owner mutations, outer checkpoint persistence and outer commit/abort. T58 tests the complete ordering.
- Result ingestion performs several independent preflight reads. C05 must revalidate all acceptance preconditions from canonical snapshots while the same owner lease is held, before the inner prepare or any mutation. Pre-lock checks cannot authorize a result. T59 injects competing changes and requires a zero-mutation refusal.

These are source-confirmed integration facts and design gaps; no runtime code was changed and no concurrency exploit was reproduced. C05 remains NOT FROZEN.


## 14. One-time budget binding compatibility

C05-SRC-31 notes that `CycleRuntime.__init__()` currently assigns `scheduler.budget = budget` when the scheduler has no budget. Therefore C05 cannot simply make the attribute read-only without preserving this supported initialization path. The contract now specifies a lock-protected `bind_budget_once()` allowed only before task registration/runtime use, followed by a read-only reference; CycleRuntime must call this method. T60 tests successful initial binding and all later rebind refusals. No runtime source changed; C05 remains NOT FROZEN.


## 15. Full runtime call graph under the owner lease

C05-SRC-32 adds a nested-lock condition beyond individual scheduler/budget methods: CycleRuntime.cycle_id, `_run()` and `_persist_snapshot()` call state snapshot/revision, scheduler configuration/snapshot and BudgetManager.snapshot while the outer owner lease is held. T56 now requires a full `CycleRuntime.ingest_result()` success and compensation path under bounded timeouts. This remains a potential implementation deadlock, not a reproduced current defect. No runtime/test source changed.


## 16. Runtime collaborator identity binding

C05-SRC-33 records that CycleRuntime exposes state, scheduler, store, journal, budget, evidence, validator, agents and coordinators as directly rebindable public attributes. A lease on one owner set is invalid if runtime methods can be redirected to different objects mid-operation. The contract now requires read-only references and identity stability through the complete lease. It also resolves the scheduler-only budget construction case to one canonical runtime/scheduler budget object. T61 covers rebinding and constructor variants. No runtime source changed; C05 remains NOT FROZEN.


## 17. Eleventh source condition — same-host multi-process runtime ownership

C05-SRC-34 identifies a gap not closed by the proposed per-object owner mutexes: each LocalEventStore opens its own SQLite connection, while separately constructed CycleRuntime instances own separate in-memory state/scheduler/budget objects. SQLite serializes individual writes but does not serialize owner mutations between the separate _run() transaction boundaries. The contract does not currently enforce one active runtime owner per database/cycle across processes.

The proposed correction is a local-only process ownership lease acquired before the owner mutexes and before the outer operation_prepared write, with automatic process-death release and mandatory recovery/reconciliation before a successor runtime can mutate. The global order becomes process_runtime_lease → cycle_state → scheduler → budget → SQLite. T62 adds a real two-process/two-connection test; no cross-process failure has yet been reproduced and no runtime/test implementation has changed. C05 remains NOT FROZEN pending independent review of this condition.


### T62 lease-lifecycle clarification

The process ownership lease is a runtime-lifetime lease, not merely a per-method mutex: acquire it during CycleRuntime construction before scheduler budget binding or any owner/SQLite mutation; hold it until explicit idempotent close() or context-manager exit; permanently disable mutation after close(). A process-local registry must exclude duplicate runtime objects in the same process as well as an OS-level cross-process lock. Process termination releases the OS lock. A successor with an existing durable checkpoint must recover/reconcile before mutation. No garbage-collection finalizer or PID/lock-file text may be treated as ownership proof.


## 18. Latest documentation snapshot — pending independent review (2026-12-04)

The current C05 acceptance matrix and implementation plan contain T01–T62. Earlier sections above that refer to T01–T48 or T01–T53 are historical review snapshots and must not be read as describing the current matrix. The current contract/test-plan/source-audit review target is `brain-v2` commit `cd520282a19cb18cbccff3da910e6de4469202b4`; it includes the full T01–T62 matrix, T49–T62 lock/lifecycle requirements, the exact T28 adapter oracle for SRC-35, T62 caller migration, canonical file identity and recovery-owner adoption. Review all three current documents at this exact SHA. Earlier target `0126610` is historical and does not include these later T62 corrections:

`process_runtime_lease → cycle_state → scheduler → budget → SQLite`.

The current external review packet adds the post-T62 review scope, including C05-SRC-35 (outer `ingest_result()` can commit an `accepted=False` refusal without an inner result-commit envelope), the exact T28 adapter fixtures, T62 runtime-lifetime lease semantics, and the corrected T49/T55/T58 lock-order assertions. These changes have not yet received an independent review. C05 remains NOT FROZEN; no runtime or C05 test code has been implemented. The verified 672-pass GitHub Actions run is the pre-C05 repository baseline only, not C05 coverage.


### Latest T62 review additions — SRC-36–SRC-39

The source audit now records four additional requirements: (SRC-36) migrate all runtime lifecycle callsites and test fixtures to deterministic close/context-manager use; (SRC-37) define immutable SQLite database identity using strict canonical path plus `(st_dev, st_ino)`, unify hard-link aliases, detect path replacement and reject `:memory:` for cross-process mode; (SRC-38) distinguish LocalEventStore bootstrap PRAGMAs/DDL from the cycle-scoped write boundary protected by the runtime lease; and (SRC-39) prevent a clean `recover()` from granting write authority to stale constructor-supplied owners when the recovered owners are returned only in the report. The supported resume path must use the exact recovered owner graph. These requirements have been reconciled into the contract and T62 plan but have not yet received independent review. C05 remains NOT FROZEN.


### SRC-40 — T62 dependency order

The plan now makes the foundational T62 lease slice a prerequisite for T49/T55/T58: canonical database identity, process-local registry, OS lock, fail-closed/exception-safe construction, close lifecycle and caller migration must be implemented and validated before the dependent owner-lock/ingestion tests are enabled. The complete T62 two-process/process-death/successor-recovery matrix remains the final acceptance gate. This is a plan sequencing correction; no runtime/test code changed.


### SRC-41 — EvidenceValidator owner identity

The source audit identifies that CycleRuntime accepts independent `evidence` and `validator` objects without checking `validator.store is evidence`; EvidenceValidator.store is itself publicly rebindable. T61 now requires constructor identity validation, a read-only validator.store, and validator adoption/reconstruction when the recovered EvidenceStore is adopted. The independent reviewer must verify the zero-write mismatch path and a post-recovery ingestion/validation against the exact persisted evidence owner.

SRC-41 was tightened to reject a validator supplied without a runtime EvidenceStore, in addition to mismatched `validator.store` identity. T61 must assert both constructor refusal paths before any write.

T62's source mapping now includes `brain/evidence_validator.py`, because successful owner adoption must keep the validator bound to the exact restored evidence store.
