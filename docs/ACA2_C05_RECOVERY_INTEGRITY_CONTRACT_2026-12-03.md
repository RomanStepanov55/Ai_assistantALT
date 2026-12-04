# ACA 2.0 — C05 Recovery Integrity Contract

Date: 2026-12-03  
Branch: `brain-v2`  
Status: **PROPOSED CONTRACT — NOT IMPLEMENTED**  
Parent: [C05 source/policy audit](ACA2_C05_SOURCE_POLICY_AUDIT_2026-12-03.md)

This contract supersedes ambiguous recovery behavior, not historical data. It is a specification for the next implementation phase. Proposed API names below do not claim that those classes/functions already exist.

## 1. Purpose

Provide one canonical way to inspect durable cycle state, classify uncertainty, preview narrowly permitted bookkeeping decisions, and confirm those decisions transactionally. Recovery must never execute external work or infer external truth from local bookkeeping.

C05 does not make recovery more permissive. It makes the trust boundary explicit and makes every mutation reviewable, bounded, idempotent and tied to the exact durable state inspected. Operator-confirmed mutations are bound to the state shown to the operator; the sole autonomous exception is the policy-gated bookkeeping finalization defined in §§2.6 and 16, which must repeat the same snapshot barrier immediately before writing.

## 2. Non-negotiable invariants

1. **No external replay:** inspection, recovery, preview and confirmation never rerun workers, tools, network requests, publishing, sending, purchases or other external work.
2. **No inferred truth:** a journal marker, operation row, checkpoint, result receipt, scheduler status or operator acknowledgement proves only the local fact represented by that record.
3. **Fail closed:** unknown schema, invalid hash chain, missing required data, contradictory markers, malformed values, stale proposal or incomplete bounded scan cannot be classified CLEAN.
4. **One validator/policy:** all entry points delegate to one canonical integrity validator and one finding policy.
5. **Inspection is read-only:** no operation finalization, cycle/owner state mutation or event append occurs during inspection or preview. Preview may persist only an immutable proposal-metadata row (proposal ID, normalized request, policy binding and server-generated expiry) in the proposal store; this is not a cycle-state mutation or decision event. A separate policy-gated bookkeeping finalization is an explicit exception to operator-confirmed mutation, never part of inspection; it has its own durable event and result.
6. **Explicit mutation:** operator-directed resolutions require a typed, previewed and confirmed request. Deterministic APPLIED bookkeeping finalization is the narrowly defined exception: it may run only as a separate internal policy-gated mutation after complete inspection proves every invariant, and it must append its own durable operation/event. Neither path may execute external work.
7. **Append-only history:** operator decisions are new events; the records that caused the incident are never deleted or rewritten.
8. **Idempotency:** retrying the same confirmation cannot create a second logical decision.
9. **Snapshot identity:** all inputs and findings bind to the same cycle ID, checkpoint generation/revision and journal head.
10. **Least privilege:** no arbitrary SQL, free-form state patch, force-commit, ignore-integrity-error or status setter.
11. **Bounded work:** scans have explicit event/row/time limits; hitting a limit returns INCOMPLETE, never a partial CLEAN.
12. **Local-first:** no cloud runtime service, third-party model or external network dependency.
13. **No deployment branch changes:** all work remains on `brain-v2`; `main` is deployment-sensitive.

## 3. Trust model and guarantee boundary

### 3.1 What the local database can prove

The local SQLite database can establish internal consistency among:
- the append-only event sequence and its hash chain;
- operation rows and their journal markers;
- result-commit envelopes and compensation outcomes;
- evidence rows and their journal history;
- checkpoint payloads, generations and journal anchors;
- reconstructed cycle state and scheduler snapshots.

### 3.2 What it cannot prove

The database cannot prove that an external action actually occurred merely because a local receipt or operation is committed. It also cannot provide cryptographic authenticity against an attacker who can rewrite the SQLite database and recompute all unkeyed hashes. Hashes/checksums in this contract detect row-only changes, accidental corruption and inconsistent writes; they are not a keyed signature.

Independent external outcome verification requires separate, provenance-bearing evidence. C05 must not invent that evidence or treat an operator acknowledgement as proof.

## 4. Canonical ownership and source of truth

| Record family | Canonical history | Materialized/current view | C05 rule |
|---|---|---|---|
| Event journal | Append-only `events` chain | None | Verify global sequence, previous hash, event hash, event schema and cycle identity |
| Operations | Operation marker events | `operations` row | Recompute request/result digests and bind every marker to row identity/state |
| Result ingestion | Result-commit envelope events | Cycle receipt + scheduler terminal record | Validate one shared state machine and versioned per-owner compensation proof |
| Evidence | `evidence_recorded/evidence_updated` events | `evidence_records` row | Replay checksum/status chain and compare final row |
| Cycle checkpoint | Runtime checkpoint generation and anchor | `runtime_checkpoints` | Canonical checkpoint format after migration |
| Legacy checkpoint | Historical compatibility only | `checkpoints` | Cross-check with runtime checkpoint while compatibility is retained; then retire reader/table only after migration tests |

Neither a materialized table row nor an event marker alone is sufficient when its paired record is required by the contract.

## 5. Proposed public API boundary

These are proposed C05 domain operations, not current implemented symbols.

### 5.1 Read-only operations

- `inspect_cycle(cycle_id, limits)` — returns one canonical `RecoveryInspection`.
- `list_reconciliation_cases(cursor, limit)` — bounded stable pagination over unresolved cases.
- `preview_resolution(cycle_id, request)` — validates a typed request and returns an immutable proposal. It may persist proposal metadata only; it does not mutate cycle state or append a decision event.
- `explain_finding(finding_id)` — returns source records, journal sequences, provenance, affected invariants and allowed next steps.

### 5.2 Mutating operation

- `confirm_resolution(proposal_id, confirmation)` — revalidates all preview preconditions inside one SQLite write transaction and appends exactly one decision event. It does not execute external work.

### 5.3 Compatibility entry points

- `CycleRuntime.recover()` must become an adapter to the canonical inspection/reconciliation service; it must not own a parallel validator.
- `RecoveryManager.recover()` must become a legacy compatibility adapter over the same canonical engine or be deprecated after callers/tests migrate.
- `audit_recovery_path()` must call the canonical inspection engine and expose the same finding set; it must not select a separate default reader.
- Existing report fields may be retained temporarily through adapters, but no old boolean may be reinterpreted as external success or resume authorization.

## 6. Canonical report and finding contracts

### 6.1 RecoveryInspection

Required fields:
- `cycle_id`
- `checkpoint_generation`
- `checkpoint_revision`
- `checkpoint_journal_seq`
- `journal_head_seq`
- `journal_head_hash`
- `schema_version`
- `policy_version`
- `scan_complete`
- `classification`
- `findings`
- `operation_summary`
- `evidence_summary`
- `candidate_checkpoint` (inspection-only immutable view)
- `external_outcome_status` (C05 always emits UNKNOWN; this contract never raises it)

### 6.2 Finding

Each finding contains:
- stable `finding_id` and `code`;
- `severity` and `classification` (INTEGRITY_FAILURE, BOOKKEEPING_DIVERGENCE, EXTERNAL_OUTCOME_UNCERTAIN, EVIDENCE_QUALITY, SCAN_INCOMPLETE);
- `cycle_id`, checkpoint generation/revision, relevant journal sequence(s);
- record identities (operation ID, task ID, evidence ID, proposal ID where applicable);
- source references and deterministic explanation;
- allowed resolution kinds (possibly empty);
- `blocking` and `non_resolvable` flags;
- observed values and expected invariant, without copying private payloads unnecessarily.

### 6.3 Classification vocabulary

- `CLEAN_BOOKKEEPING`: all required local records are consistent; this does not prove external truth and does not itself authorize resume. At cycle level, CLEAN is permitted only when **every** operation is in a clean terminal state: for `ingest_result`, only `(COMMITTED, accepted=True, inner COMMITTED)` or `(COMMITTED, accepted=False, inner COMPENSATED_ABORT with the fully validated proof)`; for non-ingest kinds, only a fully validated terminal `COMMITTED` or `ABORTED` operation with no result envelope. Every other operation state or pair—including `IN_PROGRESS`, `BOOKKEEPING_FINALIZATION_CANDIDATE`, `REVIEW_REQUIRED`, `RECOVERY_REFUSED`, `UNRESOLVED_ABORT`, or an incomplete scan—blocks cycle-level CLEAN. An empty operation set is clean only if all other cycle validators pass.
- `BOOKKEEPING_FINALIZATION_CANDIDATE`: a narrowly proven APPLIED operation can be finalized as bookkeeping only through the permitted policy.
- `REVIEW_REQUIRED`: one or more resolvable/uncertain findings require operator review.
- `RECOVERY_REFUSED`: durable integrity or schema is not trustworthy.
- `INCOMPLETE_SCAN`: configured row/event/time limit reached; no clean classification is permitted.

Do not expose an ambiguous `safe=True` or `success=True` as a synonym for any of these classifications.

## 7. Canonical state machines

### 7.1 Operation envelope

| Current state | Event | Next state | Rule |
|---|---|---|---|
| absent | operation_prepared | PREPARED | Requires unique op_id, cycle_id, kind, canonical request and request_hash |
| PREPARED | operation_applied | APPLIED | Requires matching op_id/kind and result digest |
| APPLIED | operation_committed | COMMITTED | Requires matching op_id/kind/result digest |
| PREPARED | operation_aborted | ABORTED | Requires matching op_id/kind and non-empty reason |
| COMMITTED | any later transition | invalid | Terminal |
| ABORTED | any later transition with same op_id | invalid | New attempt requires a new op_id |

APPLIED must never be converted to ABORTED because owners may already hold the effect. An APPLIED operation may be finalized as COMMITTED only when the durable checkpoint proves the local bookkeeping effect at or beyond the recorded revision, all owner invariants pass, all operation/journal/evidence checks pass, and no unresolved finding exists. This finalization changes bookkeeping only.

For `ingest_result` only, COMMITTED means the command outcome and local bookkeeping are durably recorded; it does not mean the task result was accepted or the worker succeeded. A completed/rejected command may be COMMITTED with `accepted=False` only when its inner result-commit envelope proves complete compensation. The outer operation and inner result-commit state machines must be cross-validated.

### 7.2 Result-commit envelope

The result-commit envelope is a sub-protocol of the enclosing `ingest_result` operation, not a second unrelated task log. Every marker must carry the outer `op_id` and canonical request/result digest references. The validator must join the inner envelope to the outer operation row and enforce the cross-protocol matrix in §8.3. The matrix applies exclusively when the outer operation row has `kind == ingest_result`. A result-commit marker attached to any other operation kind is `RESULT_ENVELOPE_OPERATION_MISMATCH`; non-ingestion operation kinds are validated only by §8.2 and must not be required to have an inner result envelope.

| Current state | Event | Next state | Retry policy |
|---|---|---|---|
| absent | result_commit_prepared | PREPARED | No retry while open |
| PREPARED | result_commit_committed | COMMITTED | Terminal; no retry |
| PREPARED | result_commit_aborted with a valid versioned per-owner compensation record | COMPENSATED_ABORT | Retry may be allowed after fresh validation |
| PREPARED | result_commit_aborted with absent, legacy, unversioned, incomplete, false or unverifiable owner proof | UNRESOLVED_ABORT | No retry; manual review. A structurally malformed event/proof schema is RECOVERY_REFUSED |
| COMMITTED | any later prepare | invalid | Terminal |

A historical boolean such as compensation_succeeded=true is never sufficient proof, including when it is a strict JSON boolean. COMPENSATED_ABORT requires a versioned, schema-validated per-owner compensation record bound to the exact outer op_id, task/agent identity, request hash and result digest. **The proof cannot be self-certified by the abort producer.** Before any owner mutation, the canonical validator obtains each live owner's snapshot through its named snapshot API, computes the canonical digest itself, and writes the full canonical before-snapshot plus digest into the durable `result_commit_prepared` marker. For cycle_state this includes the checkpoint payload and separate runtime revision; for scheduler it includes the complete versioned compensation snapshot. The prepare marker fixes the only acceptable before-snapshot, `before_digest` and owner-specific baseline metadata; none of these may first appear in the later abort marker. The adapter retains the same immutable in-memory snapshots for any immediate rollback. On process reopen the persisted snapshots may be integrity-checked, but they must never be treated as live-owner observations or used to manufacture a successful compensation proof.

The proof schema is owner-specific; it does not invent a shared revision counter for owners that do not have one. `proof_version` is the strict non-bool integer `1`; `owners` is a closed map with exactly `cycle_state` and `scheduler`; unknown/missing owner keys are rejected. Both owner entries contain `owner_type`, `before_digest`, `after_digest`, `restored` (strict boolean) and `snapshot_source`. `owner_type` must equal its map key; digests are lowercase SHA-256 hex; `restored` is strict `true`; and `snapshot_source` must equal `LIVE_OWNER_API_DURING_COMPENSATION`. Only the `cycle_state` entry contains `before_revision` and `after_revision`, both strict non-bool integers. The `scheduler` entry MUST NOT contain revision fields because the current `AgentScheduler` exposes no revision counter.

**cycle_state owner rule.** The owner is `CognitiveStateManager`. Its `StateSnapshot.revision` is runtime metadata and is not `CycleCheckpoint.revision` (the latter is a schema revision). The cycle-state digest is computed from `StateSnapshot.checkpoint.to_dict()` and deliberately excludes the separate runtime `StateSnapshot.revision`; revision is validated independently. For the current `ingest_result` mutation path, a no-mutation outcome is valid only when no forward `update_state` call returned successfully, the live checkpoint digest equals the prepare digest, and `after_revision == before_revision`. A compensated mutation is valid only when exactly one forward `update_state` call returned successfully and exactly one rollback `update_state` call returned successfully with the expected revision guard; the checkpoint digest must equal the prepare digest and `after_revision == before_revision + 2`. A method that raises after mutating without a successful typed mutation receipt, more than one forward/rollback call, a different mutator, or any other revision delta cannot be treated as compensation. The revision transition is therefore tied to the exact call receipts in this ingestion adapter, not inferred from arithmetic alone.

**scheduler owner rule.** The owner is `AgentScheduler`; it exposes no revision counter. Its current `snapshot()` is not a complete compensation snapshot: it returns task status/assignment/outcome records but omits the monotonic `_counter` and the `_assignment_ids` set. `restore_from_snapshot()` reconstructs `_counter` from assignment-ID suffixes. Because `release()` removes an assignment ID from `_assignment_ids` without decrementing `_counter`, a snapshot taken after releasing the highest-numbered assignment can have `_counter` greater than every remaining assignment suffix; restoring that snapshot can regress `_counter` and permit an ID to be reissued. Therefore the current `snapshot()`/`restore_from_snapshot()` pair is insufficient to prove exact scheduler compensation and MUST NOT be used as the C05 proof API.

C05 requires a new versioned `compensation_snapshot()` and atomic `restore_compensation_snapshot()` owner API. Version 1 of the compensation snapshot must include: `snapshot_version=1`; the complete task status/assignment/outcome mapping; a canonical `task_specs_digest` over the sorted immutable TaskSpec fields (task_id, description, dependencies, required_capabilities, priority); exact sorted `_assignment_ids`; the exact monotonic `_counter`; and `max_parallel` as a configuration guard (it must match the live scheduler and is not silently changed by restore). The validator checks that `_assignment_ids` exactly equals the non-null assignment IDs represented by task records, that `_counter` is a strict non-bool integer at least as large as every numeric assignment suffix, and that task/dependency/slot invariants pass. The scheduler digest covers every field in this versioned snapshot, including `task_specs_digest`, `_counter` and `_assignment_ids`. `restore_compensation_snapshot()` validates the full proposed state before atomically replacing `_tasks`, `_assignment_ids` and `_counter`; it refuses configuration mismatch and leaves the scheduler unchanged on validation failure. If `finish()` raises and the full live compensation snapshot differs from the prepare baseline, the adapter calls `restore_compensation_snapshot(prepare_snapshot)` and then independently obtains a fresh `compensation_snapshot()`; only exact digest equality proves restoration. If the finish failure left the complete snapshot unchanged, equal live digests are sufficient and no restore is claimed. A failed restore, incomplete snapshot, counter regression, assignment-ID mismatch or digest mismatch is unresolved. `finish()` plus its internal `_refresh_blocked()` is one logical forward scheduler mutation; `restore_compensation_snapshot()` is one logical rollback operation, but neither is represented as a numeric revision delta. The scheduler's referenced BudgetManager is not mutated by this ingest_result finish/compensation path; the adapter must assert that the budget snapshot is unchanged. The budget is a separate mutable dependency: current BudgetManager.consume() and refund() mutate usage independently of AgentScheduler, while usage is publicly mutable and limits is a publicly rebindable attribute. A scheduler mutex alone cannot serialize direct BudgetManager calls. C05 must therefore acquire a dedicated BudgetManager mutex after the scheduler mutex and before SQLite (global order: process_runtime_lease → cycle_state → scheduler → budget → SQLite), retain it through abort append, and capture/compare the same BudgetManager object identity and full snapshot() (limits plus usage) before and after compensation. All BudgetManager reads/mutators (remaining, check, consume, refund, snapshot) must use that same lock; mutable usage must not be externally writable (make BudgetUsage immutable/private or expose a defensive copy), and limits/budget binding must not be directly rebound outside a locked API. No code path may acquire budget then scheduler. If this lock/encapsulation cannot be guaranteed or the object identity/snapshot changes, compensation is unprovable and remains UNRESOLVED_ABORT. If a future ingestion path intentionally mutates budget state, it must add a separately owned and proven compensation record rather than silently extending this scheduler snapshot.

**Concurrency and durability.** The current owners do not expose a common lock: CognitiveStateManager has no internal mutex and AgentScheduler has no revision/lock. The implementation MUST introduce explicit mutexes at the adapter/owner boundary and route every mutation/read used by this protocol through those same locks. For CognitiveStateManager, the cycle_state lock must cover update_state, set_step_lists, set_evidence_ids, transition, replace_budget_snapshot, and the status, revision, checkpoint and snapshot() observation APIs; no manager/controller field may be mutated directly. Only the ingestion adapter's typed update_state call receipts count toward its 0/+2 rule. For AgentScheduler, the scheduler lock must cover assign, start, finish, release, cancel, task registration/removal, dependency_ready/status (because they call _refresh_blocked), ready_tasks/dependency_waves, _refresh_blocked itself, and all ordinary/compensation snapshot and restore APIs. max_parallel must be immutable after construction (read-only property backed by a private field). The budget reference must be exposed as a read-only property and may be bound exactly once through `bind_budget_once(budget)` under the scheduler lock, only before task registration/assignment and before any runtime operation/lease. `CycleRuntime.__init__()` must use this API instead of direct attribute assignment when injecting its initial budget. All C05-relevant `CycleRuntime` collaborator references (state, scheduler, store, journal, budget, evidence, validator, agents and coordinators) must be read-only after construction and retain exact object identity throughout the outer lease. If the scheduler already has a budget and the runtime-level budget argument is omitted, the runtime's canonical budget reference must resolve to that same object; it must not remain `None` while the scheduler consumes budget. If both references are supplied and differ, construction refuses. A second bind, replacement with a different object, or any rebind during/after runtime use is rejected. C05 itself never reconfigures either value. Any attempted budget-reference swap or configuration change during proof invalidates the proof. TaskSpec is already a frozen dataclass with tuple-valued dependency/capability fields; the scheduler lock must also cover task registration/removal so task_specs_digest cannot change during the lease. For its referenced BudgetManager, acquire a dedicated budget lock after scheduler and cover remaining, check, consume, refund and snapshot; make usage non-mutable through external references and prevent unlocked limits rebinding. The scheduler's budget object identity and complete limits/usage snapshot must be unchanged throughout ingestion compensation. This yields one global order: process_runtime_lease → cycle_state → scheduler → budget → SQLite; no code path may acquire these locks in reverse order, and no path may hold SQLite while waiting for an owner lock. Because existing methods nest (AgentScheduler.ready_tasks → dependency_ready → _refresh_blocked; assign/finish/cancel/status also call _refresh_blocked; BudgetManager.consume → check), use reentrant mutexes or private locked helpers so each operation does not deadlock by reacquiring a non-reentrant lock. This applies to every nested call, not only the cross-owner order. In particular, CycleRuntime.cycle_id, `_run()` and `_persist_snapshot()` call state.snapshot()/revision, scheduler snapshot/configuration and BudgetManager.snapshot() while the outer ingestion lease is held; these paths must use the same reentrant lock or private already-locked helper. A full CycleRuntime.ingest_result() success and compensation path must complete under the lease without self-deadlock. For the `CycleRuntime.ingest_result()` integration, acquire all required owner/dependency locks before entering `_run()` and before its outer `operation_prepared` SQLite write. Retain the same lease across outer prepare, locked precondition revalidation, inner `result_commit_prepared`, owner mutation/compensation, inner terminal marker, outer `operation_applied`, durable checkpoint persistence, and outer `operation_committed` or abort terminal write. The lease therefore covers the complete outer operation, not only the inner `ingest_agent_result()` callback. No SQLite transaction/write may occur before the owner/dependency locks are acquired, and no owner lock may be acquired while a SQLite transaction is held. Capture the canonical before-snapshots only after acquiring the lease. Under that same lease, revalidate every eligibility precondition from those exact snapshots before the inner prepare or any owner mutation: cycle status, task/assignment/agent identity, RUNNING status, duplicate-result/idempotency state, dispatch-assignment parity, task-spec/config digest and budget object identity. Pre-lock snapshots and preflight checks are advisory only and must never authorize mutation. If a condition changed, issue a typed refusal with zero owner mutation and do not replay the worker. Hold the lease through the success terminal writes as well as abort: after the inner terminal marker, keep locks while `_run()` applies the outer result, persists the durable checkpoint, and commits the outer operation. For a failed path, retain locks through the abort marker/outer terminal classification. This ordering enforces process_runtime_lease → cycle_state → scheduler → budget → SQLite end-to-end. A SQLite lock is not an owner lock. The prepare marker is committed durably before any owner mutation. After compensation, open BEGIN IMMEDIATE, obtain all live owner/dependency snapshots while the locks remain held, compute the after digests itself, append the abort marker and commit that marker in the same SQLite transaction. If a shared lock cannot be acquired or proven to cover every mutator/read path, compensation is unprovable and the envelope remains UNRESOLVED_ABORT. Process reopen/reconstruction never supplies a live-owner proof.

The abort cannot supply or override either `after_digest` or either after-snapshot; the validator obtains both after-snapshots from the live APIs and computes the digests. The abort marker stores the canonical after-snapshot payloads and their computed digests so a later inspection can verify the recorded proof bytes, but a reopened/reconstructed owner can never create or repair that proof. Each after digest must equal its prepare baseline. The outer envelope includes the same proof version, owner set and validator-computed proof digest. Missing baseline, a baseline first introduced by the abort, producer-supplied after digest, unavailable live owner API/lock, incomplete scheduler compensation snapshot, counter/assignment-ID mismatch, reconstructed/reopened snapshot or digest mismatch cannot establish COMPENSATED_ABORT and leaves the envelope UNRESOLVED_ABORT. Structurally malformed proof/event data—invalid field types, invalid proof_version, extra/unknown owner keys, owner_type not matching its key, invalid snapshot_source, an invalid cycle_state revision transition, or revision fields on scheduler—produces RECOVERY_REFUSED. Neither outcome permits retry or T29 acceptance. Historical true markers remain untrusted. The current implementation's `ingest_result` restores cycle state but does not restore or compare the scheduler after a failing finish call. `AgentScheduler.finish()` mutates task status/outcome before refreshing blocked dependents, while the durable checkpoint reconstructs scheduler state from cycle dispatch records and stores only max_parallel in extras. A failure after scheduler mutation can therefore leave live scheduler state divergent while the checkpoint contains the rolled-back dispatch state. This contract does not prove external work did not occur.

A retry after a validated compensated abort means only local re-ingestion of the same durable validated result request. It must never rerun the worker or any external action. The enclosing `ingest_result` operation row already stores the full result request; the result-commit envelope must be linked to that operation via `op_id` and canonical request/result digest. A new ingestion attempt uses a new outer `op_id`, while preserving the same task/agent identity and result digest; reusing the old committed op_id returns its cached outcome and is not a retry. If the durable result cannot be recovered and verified, the case remains unresolved and no worker replay is allowed.

### 7.3 Evidence history

For each `(cycle_id, evidence_id)`:
1. Exactly one initial `evidence_recorded` event creates the identity and initial checksum.
2. The row's `recorded_seq` equals that event sequence.
3. Each `evidence_updated` event references the previous checksum and includes the new checksum and status_from/status_to.
4. Event order is strictly increasing and status transitions follow `allowed_status_transition`.
5. The final checksum/status reconstructed from the event chain equals the row payload/checksum/status.
6. Orphan, duplicate, missing, malformed, reordered or forked markers are blockers.

Evidence replacement is additive in provenance: a new record is preferred where a change would rewrite source identity or erase contradiction history.

## 8. Required validators

### 8.1 Global journal validator

- Validate strict sequence continuity and hash linkage.
- Validate strict JSON with duplicate-key rejection.
- Validate event type and payload schema, cycle ID, non-bool integer sequence and allowed fields.
- Unknown event types fail closed for recovery; bounded unknown metadata cannot be silently ignored.

### 8.2 Operation-row/journal validator

For every operation row:
- strict string IDs/kind/state;
- request/result must decode to expected object types;
- recompute `request_hash(kind, request)`;
- compare prepare marker `op_id/kind/request_hash` to the row;
- compare every applied/committed/aborted marker `op_id/kind` to the row;
- bind the applied result to a canonical result digest stored in the applied and terminal markers;
- verify exact state/marker transition and sequence positions;
- detect missing, duplicate, orphan, contradictory and dangling records;
- reject malformed sequence values, including bools where integers are expected.

### 8.3 Result-commit validator

This validator and its outer × inner matrix apply only to an operation whose stored `kind` is exactly `ingest_result`. For every other kind, any attached result-commit envelope is `RESULT_ENVELOPE_OPERATION_MISMATCH`; absence of an envelope is normal and must not block an otherwise valid operation.

- One shared pure state-machine validator used by RecoveryManager adapter, CycleRuntime adapter, journal_integrity, journal_commit_inspector and RecoveryAudit.
- Snapshot the scheduler before result finalization. After an exception, verify the scheduler is unchanged or restore it through a validated owner API; if neither can be proven, compensation is false/unresolved.
- Require a versioned per-owner compensation proof bound to the enclosing operation and result digest. Validate exact owner coverage and pre/post state evidence. A strict aggregate boolean may be derived from this validated record, but a standalone boolean (including historical true) is insufficient. Never parse human-readable reason text.
- Bind every result-commit envelope to its enclosing `ingest_result` operation using `op_id`, request hash and result digest.
- Enforce the complete outer-operation × inner-result-envelope matrix below only for `kind=ingest_result`. The `accepted` field must be a strict JSON boolean. Missing, null, numeric, string or other non-boolean values produce `MALFORMED_ACCEPTED_FLAG` and `RECOVERY_REFUSED`. `APPLIED × COMMITTED` is eligible for bookkeeping finalization only when `accepted is True`; `accepted is False` or malformed/missing accepted state is `RECOVERY_REFUSED` and no finalization write is permitted. C05 always returns `external_outcome_status=UNKNOWN`; this contract never raises it, even if a local receipt or attached evidence appears persuasive.

| Outer operation | Inner envelope | Classification | Rule |
|---|---|---|---|
| PREPARED | absent | IN_PROGRESS | Outer request durable; inner protocol not yet opened |
| PREPARED | PREPARED | IN_PROGRESS | Both protocols open; no recovery replay |
| PREPARED | COMMITTED | REVIEW_REQUIRED | Inner terminal exists before outer terminal markers; preserve both, do not infer missing outer transition |
| PREPARED | COMPENSATED_ABORT | REVIEW_REQUIRED | Inner compensation exists but outer outcome is incomplete; no automatic retry/finalization |
| PREPARED | UNRESOLVED_ABORT | REVIEW_REQUIRED | Preserve unresolved state |
| APPLIED | absent | REVIEW_REQUIRED | Outer applied without any inner envelope; no inferred outcome |
| APPLIED | PREPARED | REVIEW_REQUIRED | Outer apply without inner terminal marker; no retry or finalization |
| APPLIED | COMMITTED | BOOKKEEPING_FINALIZATION_CANDIDATE | Only when `kind=ingest_result`, `accepted is True` (strict bool), and all validators prove the local bookkeeping effect; otherwise RECOVERY_REFUSED and no write |
| APPLIED | COMPENSATED_ABORT | REVIEW_REQUIRED | Rejected command lacks durable outer command outcome; do not silently infer it |
| APPLIED | UNRESOLVED_ABORT | REVIEW_REQUIRED | Partial/uncertain local effect blocks finalization |
| COMMITTED (accepted=True) | absent | RECOVERY_REFUSED | Accepted outer command has no inner commit proof |
| COMMITTED (accepted=True) | PREPARED | RECOVERY_REFUSED | Accepted outer command has non-terminal inner envelope |
| COMMITTED (accepted=True) | COMMITTED | CLEAN_BOOKKEEPING | Command durably recorded; not proof of worker or claim truth |
| COMMITTED (accepted=True) | COMPENSATED_ABORT | RECOVERY_REFUSED | Contradictory accepted/compensated result |
| COMMITTED (accepted=True) | UNRESOLVED_ABORT | RECOVERY_REFUSED | Outer commit contradicts unresolved inner result |
| COMMITTED (accepted=False) | absent | RECOVERY_REFUSED | Rejected command lacks inner outcome evidence |
| COMMITTED (accepted=False) | PREPARED | RECOVERY_REFUSED | Rejected command has dangling inner prepare |
| COMMITTED (accepted=False) | COMMITTED | RECOVERY_REFUSED | Rejected outer outcome contradicts committed inner result |
| COMMITTED (accepted=False) | COMPENSATED_ABORT | CLEAN_BOOKKEEPING | Legal rejected-command outcome only with valid versioned per-owner proof; never task success |
| COMMITTED (accepted=False) | UNRESOLVED_ABORT | RECOVERY_REFUSED | Outer commit cannot hide unresolved inner effects |
| COMMITTED (accepted is not a strict boolean) | any inner state | RECOVERY_REFUSED | `MALFORMED_ACCEPTED_FLAG`; do not coerce or infer acceptance |
| ABORTED | absent | REVIEW_REQUIRED | Abort marker may have been lost; retain unresolved outcome |
| ABORTED | PREPARED | REVIEW_REQUIRED | Lost/missing inner abort marker; outer abort does not prove inner compensation |
| ABORTED | COMMITTED | RECOVERY_REFUSED | Contradictory terminal states |
| ABORTED | COMPENSATED_ABORT | REVIEW_REQUIRED | Conflicting terminal outcomes; never auto-CLEAN |
| ABORTED | UNRESOLVED_ABORT | REVIEW_REQUIRED | Preserve unresolved partial effect; no retry |
| any terminal | any later prepare for same `op_id` | RECOVERY_REFUSED | Terminal `op_id` cannot be reused |
- Permit only local re-ingestion of the same verified durable result after a compensated abort; never rerun a worker. If the request is missing/unverifiable, retain unresolved status.
- Reject retry after commit; unresolved abort remains open for review.
- Validate task_id/agent_id identity consistency across all markers.
- Validate committed scheduler status vocabulary but do not infer claim truth from it.

### 8.4 Evidence journal validator

- Replay initial and update checksum chain.
- Validate `recorded_seq`, previous/new checksums, identity and status transitions.
- Compare reconstructed final record with row.
- Require exact one-to-one marker/row mapping.

### 8.5 Checkpoint validator

- Runtime checkpoint is canonical.
- Validate schema version, cycle ID, generation and revision as strict non-bool integers/strings as applicable.
- Validate payload checksum.
- Store and verify the journal anchor event hash as part of the checkpoint binding.
- During migration, compare legacy and runtime checkpoint cycle ID, payload identity, anchor sequence and event hash. Any divergence blocks clean recovery.
- Legacy checkpoint payload requires a versioned checksum or must be treated as untrusted compatibility input.
- No silent fallback from a corrupt runtime checkpoint to the legacy checkpoint.

### 8.6 Cross-owner validator

- Bind cycle state, scheduler snapshot, dispatch records, result receipts, evidence and budget to the same cycle ID and checkpoint generation/revision.
- Validate every serialized field type before membership, sorting or indexing.
- Unknown/missing/non-string result status is MALFORMED_RESULT_STATUS, not an ordinary failure.
- Catch validator exceptions at the inspection boundary and convert them to typed blockers while preserving diagnostic exception class.
- One malformed field cannot abort the report or produce CLEAN.

### 8.7 Cycle-level aggregate classification

The cycle classifier must aggregate every operation row and every inner result envelope; it may not omit open operations merely because they have no terminal marker. `PREPARED × absent` and `PREPARED × PREPARED` are `IN_PROGRESS` at the operation-pair level and emit `CYCLE_HAS_IN_PROGRESS_OPERATION` at cycle level. Any `IN_PROGRESS`, `REVIEW_REQUIRED`, `RECOVERY_REFUSED`, `UNRESOLVED_ABORT`, `BOOKKEEPING_FINALIZATION_CANDIDATE`, `INCOMPLETE_SCAN` or partially finalized batch blocks `CLEAN_BOOKKEEPING`. A batch finalization that commits one candidate and then fails on another must emit `PARTIAL_FINALIZATION`/`REVIEW_REQUIRED`; the committed first operation remains durable, but the cycle cannot be described as clean while any candidate remains. Cycle-level CLEAN is possible only under the exact terminal-state predicate in §6.3, after all validators complete.

## 9. Resolution policy matrix

| Finding family | Allowed action | Forbidden interpretation |
|---|---|---|
| Clean local bookkeeping | No decision required | Not proof of external outcome |
| APPLIED operation with complete durable proof | Narrow bookkeeping finalization, automatic only under explicit invariant gate or preview/confirm during migration | Not replay; not proof that an external service acted |
| Unknown external outcome | ACKNOWLEDGE_UNCERTAINTY, DEFER_REVIEW, ABANDON_CYCLE | Cannot mark success or clear uncertainty |
| New independent evidence | ATTACH_EVIDENCE followed by fresh inspection | Cannot rewrite old evidence or auto-promote a claim |
| Deterministic bookkeeping discrepancy | RECLASSIFY_BOOKKEEPING only for a named, mechanically proven rule | No arbitrary SQL/state patch |
| Broken journal hash chain | No resolution command | Never override or rebuild silently |
| Unknown schema/version | No resolution command | Never guess schema interpretation |
| Invalid checkpoint checksum or missing required durable record | No resolution command | Never reconstruct missing truth from heuristics |
| Contradictory terminal markers | No force-commit/force-abort | Never choose a winner without authoritative evidence |
| False/missing/malformed/legacy compensation flag or missing per-owner proof | Keep unresolved; evidence may be attached for investigation | Never treat as compensated or retryable |
| Incomplete bounded scan | DEFER_REVIEW only if the case is retained as unresolved | Never classify partial scan CLEAN |

Exact mapping of every emitted finding code to this table is mandatory before implementation. There is one default only: any unknown/unregistered code maps to `RECOVERY_REFUSED`, `blocking=true`, `non_resolvable=true`, with no permitted action. No secondary review-only fallback classification exists.

### 9.1 Canonical finding-code → classification/resolution map (pre-implementation baseline)

This map is normative. Implementations and compatibility adapters must emit these codes consistently; no adapter may downgrade a code. Any newly emitted code not listed here defaults to `RECOVERY_REFUSED`, `blocking=true`, `non_resolvable=true`, no resolution kinds, until this contract is amended.

| Finding code | Classification | Blocking / resolvable | Permitted action |
|---|---|---|---|
| REQUEST_HASH_MISMATCH, RESULT_DIGEST_MISMATCH, MARKER_IDENTITY_MISMATCH, MARKER_KIND_MISMATCH, RESULT_ENVELOPE_OPERATION_MISMATCH | RECOVERY_REFUSED | blocking / non-resolvable | none |
| UNEXPECTED_ACCEPTED_FIELD | RECOVERY_REFUSED | blocking / non-resolvable | none |
| INVALID_JOURNAL_HASH_CHAIN, UNKNOWN_EVENT_TYPE, UNKNOWN_SCHEMA_VERSION, MALFORMED_EVENT_SCHEMA, DUPLICATE_TERMINAL, TERMINAL_WITHOUT_PREPARE, ORPHAN_TERMINAL, CONTRADICTORY_TERMINAL, DUPLICATE_PREPARE, CROSS_PROTOCOL_STATE_MISMATCH | RECOVERY_REFUSED | blocking / non-resolvable | none |
| MALFORMED_ACCEPTED_FLAG, MALFORMED_RESULT_STATUS, MALFORMED_PROPOSAL_EXPIRY, COMPENSATION_PROOF_INVALID, COMPENSATION_OWNER_UNKNOWN, COMPENSATION_SNAPSHOT_SOURCE_INVALID, COMPENSATION_REVISION_TRANSITION_INVALID | RECOVERY_REFUSED | blocking / non-resolvable | none |
| COMPENSATION_OWNER_MISSING, COMPENSATION_BASELINE_MISMATCH, COMPENSATION_AFTER_DIGEST_UNVERIFIED, COMPENSATION_SNAPSHOT_MISMATCH | REVIEW_REQUIRED | blocking / unresolved abort; no retry or finalization | DEFER_REVIEW, ABANDON_CYCLE |
| CHECKPOINT_PARITY_MISMATCH, CHECKPOINT_ANCHOR_MISMATCH, CHECKPOINT_CHECKSUM_INVALID, SNAPSHOT_IDENTITY_MISMATCH, EVIDENCE_HISTORY_INVALID, EVIDENCE_JOURNAL_ROW_MISMATCH | RECOVERY_REFUSED | blocking / non-resolvable | none |
| MISSING_NONTERMINAL_MARKER, DANGLING_PREPARE, OUTER_INNER_STATE_INCOMPLETE, CYCLE_HAS_IN_PROGRESS_OPERATION, PARTIAL_FINALIZATION | REVIEW_REQUIRED | blocking / resolvable only by DEFER_REVIEW or ABANDON_CYCLE where allowed | DEFER_REVIEW, ABANDON_CYCLE |
| UNRESOLVED_ABORT, STALE_PROPOSAL, STALE_FINALIZATION_CANDIDATE | REVIEW_REQUIRED | blocking / no automatic retry or finalization | DEFER_REVIEW; stale cases require fresh inspection/preview, not a resolution override |
| INCOMPLETE_SCAN | INCOMPLETE_SCAN | blocking / non-resolvable until a complete bounded scan is run | no resolution override; rerun a complete scan |
| CLEAN_BOOKKEEPING | CLEAN_BOOKKEEPING | non-blocking only after every validator passes | no operator repair |
| BOOKKEEPING_FINALIZATION_CANDIDATE | BOOKKEEPING_FINALIZATION_CANDIDATE | non-blocking only after every validator passes | no operator repair; candidate may use §16 gate |

The exact emitted-code registry must be implemented as a closed enum and reviewed against this table before runtime work. Every code has exactly one classification. `CROSS_PROTOCOL_STATE_MISMATCH` is refusal-only; `OUTER_INNER_STATE_INCOMPLETE` is review-only; `CYCLE_HAS_IN_PROGRESS_OPERATION` is the cycle-aggregate code for open PREPARED pairs. `MISSING_NONTERMINAL_MARKER` is reserved exclusively for T05's single missing non-terminal journal marker and MUST NOT be emitted by the §8.3 cross-protocol matrix. The exact T28 matrix oracle is normative:

| Outer × inner cell | Exact finding code | Cell classification |
|---|---|---|
| PREPARED × absent | CYCLE_HAS_IN_PROGRESS_OPERATION | IN_PROGRESS pair; cycle finding is REVIEW_REQUIRED |
| PREPARED × PREPARED | CYCLE_HAS_IN_PROGRESS_OPERATION | IN_PROGRESS pair; cycle finding is REVIEW_REQUIRED |
| PREPARED × COMMITTED | OUTER_INNER_STATE_INCOMPLETE | REVIEW_REQUIRED |
| PREPARED × COMPENSATED_ABORT | OUTER_INNER_STATE_INCOMPLETE | REVIEW_REQUIRED |
| PREPARED × UNRESOLVED_ABORT | OUTER_INNER_STATE_INCOMPLETE | REVIEW_REQUIRED |
| APPLIED × absent | OUTER_INNER_STATE_INCOMPLETE | REVIEW_REQUIRED |
| APPLIED × PREPARED | OUTER_INNER_STATE_INCOMPLETE | REVIEW_REQUIRED |
| APPLIED × COMMITTED, accepted=true | BOOKKEEPING_FINALIZATION_CANDIDATE | BOOKKEEPING_FINALIZATION_CANDIDATE |
| APPLIED × COMMITTED, accepted=false | CROSS_PROTOCOL_STATE_MISMATCH | RECOVERY_REFUSED |
| APPLIED × COMPENSATED_ABORT | OUTER_INNER_STATE_INCOMPLETE | REVIEW_REQUIRED |
| APPLIED × UNRESOLVED_ABORT | OUTER_INNER_STATE_INCOMPLETE | REVIEW_REQUIRED |
| COMMITTED accepted=true × absent | CROSS_PROTOCOL_STATE_MISMATCH | RECOVERY_REFUSED |
| COMMITTED accepted=true × PREPARED | CROSS_PROTOCOL_STATE_MISMATCH | RECOVERY_REFUSED |
| COMMITTED accepted=true × COMMITTED | no finding | CLEAN_BOOKKEEPING candidate |
| COMMITTED accepted=true × COMPENSATED_ABORT | CROSS_PROTOCOL_STATE_MISMATCH | RECOVERY_REFUSED |
| COMMITTED accepted=true × UNRESOLVED_ABORT | CROSS_PROTOCOL_STATE_MISMATCH | RECOVERY_REFUSED |
| COMMITTED accepted=false × absent | CROSS_PROTOCOL_STATE_MISMATCH | RECOVERY_REFUSED |
| COMMITTED accepted=false × PREPARED | CROSS_PROTOCOL_STATE_MISMATCH | RECOVERY_REFUSED |
| COMMITTED accepted=false × COMMITTED | CROSS_PROTOCOL_STATE_MISMATCH | RECOVERY_REFUSED |
| COMMITTED accepted=false × COMPENSATED_ABORT | no finding, only with valid proof | CLEAN_BOOKKEEPING candidate |
| COMMITTED accepted=false × UNRESOLVED_ABORT | CROSS_PROTOCOL_STATE_MISMATCH | RECOVERY_REFUSED |
| COMMITTED with non-boolean accepted × any inner | MALFORMED_ACCEPTED_FLAG | RECOVERY_REFUSED |
| ABORTED × absent | OUTER_INNER_STATE_INCOMPLETE | REVIEW_REQUIRED |
| ABORTED × PREPARED | OUTER_INNER_STATE_INCOMPLETE | REVIEW_REQUIRED |
| ABORTED × COMMITTED | CROSS_PROTOCOL_STATE_MISMATCH | RECOVERY_REFUSED |
| ABORTED × COMPENSATED_ABORT | OUTER_INNER_STATE_INCOMPLETE | REVIEW_REQUIRED |
| ABORTED × UNRESOLVED_ABORT | OUTER_INNER_STATE_INCOMPLETE | REVIEW_REQUIRED |
| Any terminal outer state × later prepare for same op_id | DUPLICATE_PREPARE | RECOVERY_REFUSED |

No other code is permitted for a T28 cell. T05's exact split remains separate: orphan/duplicate/terminal-without-prepare/contradictory journal terminal → `RECOVERY_REFUSED` and `non_resolvable=true`; one missing non-terminal journal marker with an otherwise intact chain → `MISSING_NONTERMINAL_MARKER`, `REVIEW_REQUIRED` and `non_resolvable=false`. `DUPLICATE_TERMINAL` is a second terminal after a valid prepare/terminal sequence; `TERMINAL_WITHOUT_PREPARE` is a terminal marker with no preceding prepare.

All request digests in all validators are computed through the one existing `LocalEventStore.request_hash(kind, request)` path, which itself uses the repository's canonical `_canonical` serialization. No validator may implement an independent JSON serialization or digest recipe. The result digest uses the same canonical serializer helper with a separately domain-tagged payload; the exact domain tag and canonical bytes are frozen with the validator implementation tests before implementation is accepted.

## 10. Preview/confirm protocol

Expiry has one source and one representation: `expires_at_utc_epoch_seconds` is a strict non-bool integer containing Unix UTC epoch seconds. **The server creates the expiry during preview; the client never chooses or extends it.** While creating the immutable proposal-metadata row, preview begins its proposal-store write transaction, obtains exactly one SQLite timestamp using `CAST(strftime('%s','now') AS INTEGER)` on that connection, and sets `expires_at_utc_epoch_seconds = preview_now_utc_epoch_seconds + SERVER_POLICY_TTL_SECONDS`. `SERVER_POLICY_TTL_SECONDS` is a bounded server-side policy constant; it is not a request field. Any client-supplied expiry/TTL field is rejected as `MALFORMED_PROPOSAL_EXPIRY` and no proposal is issued. During `confirm_resolution`, after `BEGIN IMMEDIATE`, the implementation obtains exactly one new timestamp using SQLite `CAST(strftime('%s','now') AS INTEGER)` on that same connection and stores it as `server_now_utc_epoch_seconds`. No runtime clock, client clock, ISO string, floating-point timestamp or second clock read participates in either calculation/comparison. A proposal is stale when `server_now_utc_epoch_seconds >= expires_at_utc_epoch_seconds`. The preview timestamp establishes the deadline; the confirmation timestamp tests it.

A proposal must bind:
- proposal ID unique within the cycle and idempotency key unique within the cycle (database uniqueness on `(cycle_id, idempotency_key)`); a key observed in another cycle must never return or mutate that other cycle's decision;
- an immutable server-derived normalized request; client-supplied write sets/event lists are never authoritative;
- cycle ID;
- checkpoint generation and revision;
- journal head sequence and hash;
- sorted finding IDs and canonical issue fingerprint;
- requested resolution kind and normalized parameters;
- policy and schema version;
- evidence references and current status;
- exact records/events to be written;
- expected post-confirm classification;
- expiry/validity boundary.

Confirmation must begin `BEGIN IMMEDIATE`, obtain the single SQLite UTC epoch-seconds timestamp defined above from that same connection (never from a client-supplied timestamp), re-read the database and independently recompute the allowed write set from the stored typed request and current policy. It must ignore/reject any client-supplied list of records/events to write. Compare all bound values, including expiry using that single trusted timestamp (the proposal is valid only while `server_now_utc_epoch_seconds < expires_at_utc_epoch_seconds`; at or after expiry it is stale), generation, revision, journal head, issue fingerprint, evidence status, schema and policy. Client timestamps are informational only and cannot extend validity. Any mismatch or expired proposal returns `STALE_PROPOSAL` and writes nothing; do not silently rebase a human decision. The idempotency key is unique within the cycle and cannot resolve to a decision from another cycle. The post-confirm classification and remaining findings must be computed from the transaction's resulting state before the transaction exits; if a consistent classification cannot be produced, roll back.

The transaction appends one immutable resolution-decision event and writes the idempotency record atomically. Unique constraints protect `(cycle_id, proposal_id)` and `(cycle_id, idempotency_key)`. A retry after ambiguous client response returns the existing decision without appending another. If any write fails, the whole transaction rolls back.

The response must include the post-state classification and remaining findings computed from the transaction's resulting state before the transaction exits. An optional post-commit read-only inspection may detect a subsequent concurrent change, but it cannot retroactively rewrite the committed decision or replace the transaction-bound classification. A decision never deletes or rewrites original findings/events.

## 11. Operator decision semantics

- `ACKNOWLEDGE_UNCERTAINTY`: records that the external outcome remains unknown; may close the active notification only if policy permits. It does not mark the cycle or task successful.
- `ABANDON_CYCLE`: records that the operator stops pursuing the cycle while preserving incomplete/failed status and all source records. It does not delete tasks/evidence/events.
- `ATTACH_EVIDENCE`: appends a provenance-bearing record and triggers re-inspection; it does not mutate prior evidence. It cannot set `external_outcome_status=KNOWN` under any circumstance in C05, including when the attached item appears independent or carries provenance, identity and freshness. `external_outcome_status` remains UNKNOWN in every C05 inspection and response. Verification by an independent external-outcome service is a separate contract and is not an ATTACH_EVIDENCE side effect.
- `RECLASSIFY_BOOKKEEPING`: applies one exact mechanical rule whose preconditions were proved by inspection and bound in the proposal.
- `DEFER_REVIEW`: retains the incident as unresolved and records the deferral. It is not completion.

No action may use private/account data or the operator's identity/style for model learning. Any such use requires a separate explanation and explicit permission.

## 12. Boundedness and concurrency

- Define explicit maximum events, operations, evidence rows, payload bytes and wall-clock budget.
- Every query is deterministic and paginated; cursors bind to the journal head.
- If the scan budget is exceeded, return INCOMPLETE_SCAN with the last verified cursor and do not produce a clean result.
- Use `BEGIN IMMEDIATE` for confirmation and preserve checkpoint generation CAS. The same transaction/lock barrier is mandatory for automatic bookkeeping finalization.
- Two different proposals based on the same generation cannot both mutate it.
- Two processes confirming the same proposal/idempotency key produce one decision.
- Multi-host/distributed transactions are out of scope.

### 12.1 Same-host multi-process runtime ownership

The owner mutexes in §7.2 serialize threads sharing the same in-memory owner objects; they do not serialize independently constructed CycleRuntime instances in separate processes. Each LocalEventStore opens its own SQLite connection, and SQLite write serialization does not protect the separate in-memory state/scheduler/budget objects between committed write boundaries.

C05 requires one exclusive, local-only runtime ownership lease scoped to the canonical SQLite database path and cycle identity. The lease is acquired during successful CycleRuntime construction, before scheduler budget binding and before any cycle-scoped owner or SQLite mutation (operation prepare, result/evidence/journal event, checkpoint or owner state). LocalEventStore connection setup, PRAGMAs and idempotent schema bootstrap necessarily occur before CycleRuntime receives the already-open store; they are outside the cycle-ownership lease boundary and must remain safe under SQLite's own serialization. Do not claim the runtime lease protects those bootstrap operations. It remains held for the runtime object's active lifetime and is released only by explicit idempotent close() or context-manager exit; close() permanently disables further mutation through that runtime. Garbage-collection finalizers are not an accepted release mechanism. Process termination must release the OS-level lock automatically.

The implementation must combine (a) an OS-level advisory lock that provides real same-host cross-process exclusion on every supported operating system and (b) a process-local registry protected by a thread-safe lock, because an OS file lock alone is not assumed to exclude a second independently constructed runtime object in the same process. LocalEventStore exposes an immutable database_identity captured from the opened main database: strict canonical real path plus filesystem identity (st_dev, st_ino). The authoritative lock key uses filesystem identity plus cycle_id, so relative/absolute, symlink and hard-link aliases to the same file converge on one lease; hard links are intentionally treated as the same database. The stable local lock-file name is derived from that key. PID text, file existence, stale-file cleanup or lock-file contents are never proof of ownership. Revalidate the canonical path against the captured filesystem identity before every protected runtime operation and recovery/finalization; path replacement, disappearance or uncertain identity fails closed before any cycle mutation. `:memory:` and unnamed databases are unsupported for cross-process CycleRuntime ownership and must fail closed rather than silently downgrade. Unsupported platforms, lock errors and uncertain ownership fail closed with a typed ownership-busy/unsupported error before budget binding, the first cycle-scoped SQLite write/outer operation_prepared, or owner mutation.

The full lock order is process_runtime_lease → cycle_state → scheduler → budget → SQLite. No path may wait for the process lease while holding an owner lock or SQLite transaction. The process lease is the outer lifetime boundary; the owner locks are acquired inside it for each protected operation and retained through its durable terminal marker. A successor may acquire the lease only after the previous owner releases/exits. If a durable checkpoint exists, the successor must complete the canonical recover()/reconciliation path successfully before any mutation; constructor-provided state is not write authority. Write authority must be bound to the exact canonical owner graph that passed recovery, including the EvidenceValidator bound to the adopted EvidenceStore. A report-only recover() that returns separate restored owners must not set write authority on a runtime that still references stale constructor-supplied state/scheduler/evidence/budget/validator. The supported resume path must either construct the writable runtime from the recovered graph or atomically adopt that graph before setting the durable generation; otherwise the runtime remains read-only. A failed/incomplete/refused recovery leaves the successor read-only for that cycle. A runtime after close() cannot mutate, recover with write side effects, or reacquire implicitly.

T62 must use two real processes, independent owner graphs and separate SQLite connections against one temporary database. It must prove that a second runtime is excluded before budget binding, outer operation_prepared and owner mutation; duplicate runtime construction in one process is also excluded; abrupt owner-process termination releases the OS lock; a successor cannot mutate until successful recovery; close() is idempotent and permanently disables mutation; and no worker/tool/network callback occurs. Do not substitute FakeStore, an in-process mutex, PID text or lock-file deletion for the actual OS lock.

**Runtime lifecycle integration is part of T62, not a follow-up cleanup.** Every existing production and test construction site must explicitly close the runtime or use its context manager. `CycleRuntime.close()` releases only the runtime ownership lease; it does not close caller-owned state, scheduler, budget or LocalEventStore collaborators. A failed constructor must release any lease it already acquired. Close must be serialized with protected operations: once closing starts, reject new operations and do not release the OS lock until every in-flight operation has reached its outer terminal marker. The implementation must not rely on garbage-collection finalizers. Update shared test fixtures and every same-process successor test so the prior runtime is closed before a second runtime for the same database/cycle is constructed.


## 13. Migration and rollout order

1. Freeze finding codes and the finding-to-resolution policy matrix.
2. Implement pure validators for operation, result-commit, evidence, checkpoint and cross-owner records.
3. Compose them in one canonical read-only inspection service.
4. Make RecoveryAudit call that service; remove fake-only clean-path confidence and add real LocalEventStore tests.
5. Make CycleRuntime recovery delegate to the canonical validator. Separate inspection from bookkeeping finalization.
6. Make RecoveryManager a compatibility adapter; cross-check legacy/runtime checkpoint rows while both formats exist.
7. Implement the foundational T62 runtime-lifetime lease/database identity/close lifecycle and migrate every production/test caller before enabling any test or implementation path that depends on process_runtime_lease (especially T49, T55 and T58). Validate same-process and two-process exclusion, process-death release and successor recovery before declaring the lease ready.
8. Migrate remaining callers/tests, then deprecate the legacy reader and legacy checkpoint only after parity and migration tests pass.
8. Implement typed proposal/confirmation with append-only decision event, transaction and idempotency.
9. Add adversarial, multiprocess and crash tests.
10. Run the full suite, record exact CI run, update ledger and commit only on `brain-v2`.

No wholesale rewrite, no deletion of historical records, no arbitrary repair script, and no generated-code execution.

## 14. Required adversarial acceptance matrix

| ID | Mutation/scenario | Required outcome |
|---|---|---|
| T01 | Operation row request changed, journal untouched | REQUEST_HASH_MISMATCH; not CLEAN |
| T02 | Operation kind/hash changed in row or prepare marker | MARKER_IDENTITY_MISMATCH |
| T03 | Operation result changed without matching result digest | RESULT_DIGEST_MISMATCH |
| T04 | Applied/terminal marker kind differs from row | MARKER_KIND_MISMATCH |
| T05 | Missing/duplicate/orphan operation marker | Orphan/duplicate/terminal-without-prepare or contradictory terminal marker: `RECOVERY_REFUSED` + `non_resolvable=true`; a single missing non-terminal marker with an otherwise valid chain: `REVIEW_REQUIRED` + `non_resolvable=false` |
| T06 | Result abort with a versioned per-owner compensation proof then retry | Accepted only under retry policy and fresh owner validation; historical standalone boolean true is unresolved |
| T07 | Result abort false/missing/null/string/malformed then retry | UNRESOLVED_ABORT; retry rejected |
| T08 | Result commit then a new prepare for the same task/envelope identity | DUPLICATE_PREPARE; retry rejected. DUPLICATE_TERMINAL is reserved for a duplicate terminal marker, not a prepare after terminal. |
| T09 | Same sequence tested through every inspector/adapter | Identical canonical finding set |
| T10 | Evidence row payload+checksum changed, journal unchanged | EVIDENCE_JOURNAL_ROW_MISMATCH |
| T11 | Evidence update missing/duplicate/reordered/forked | EVIDENCE_HISTORY_INVALID |
| T12 | Legacy/runtime checkpoint divergence | CHECKPOINT_PARITY_MISMATCH |
| T13 | Checkpoint anchor points to wrong cycle/hash | CHECKPOINT_ANCHOR_MISMATCH |
| T14 | Missing/invalid schema, revision, generation or checksum | RECOVERY_REFUSED |
| T15 | Malformed receipt status (missing/null/list/dict/unknown) with FAILED scheduler | MALFORMED_RESULT_STATUS |
| T16 | Malformed dispatch task_id/status (list/dict/null) | Typed finding; recover() does not raise |
| T17 | Two or more safe APPLIED candidates; inject failure on the second bookkeeping commit | Exactly one decide step; preserve the first committed operation explicitly, report partial finalization, never claim all candidates finalized or that no mutation occurred |
| T18 | Audit snapshot belongs to another cycle/revision | SNAPSHOT_IDENTITY_MISMATCH |
| T19 | Preview then journal/generation/evidence/policy changes | STALE_PROPOSAL; no write |
| T20 | Same idempotency key confirmed twice or concurrently | One durable decision |
| T21 | Process dies at each confirmation write boundary | Either no decision or one complete decision |
| T22 | Recovery called repeatedly | No external worker/tool/network call and no duplicate logical effect |
| T23 | Result receipt says success but claims have no supporting evidence | Execution bookkeeping may be recorded; claims remain unverified |
| T24 | Scan exceeds limits | INCOMPLETE_SCAN; never CLEAN |
| T25 | Scheduler.finish mutates scheduler then raises; receipt rollback succeeds | Compensation is not marked successful unless scheduler is also proven restored |
| T26 | Result-commit envelope task/agent/op_id/request digest does not match the outer operation row | RESULT_ENVELOPE_OPERATION_MISMATCH |
| T27 | Process interruption after result prepare | Local result may be re-ingested only from the same verified durable request; worker is never called again; otherwise unresolved |
| T28 | Enumerate every outer × inner pair in §8.3 | Assert exactly the per-cell code in §9.1's T28 oracle table; no alternatives are accepted. `MISSING_NONTERMINAL_MARKER` is T05-only. Include the legal T29 pair, malformed accepted flag, all refusal cells, all review cells and both PREPARED IN_PROGRESS cells |
| T29 | Rejected command has accepted=False, outer COMMITTED and inner COMPENSATED_ABORT | Legal only with a valid versioned per-owner compensation proof; outer COMMITTED means durable rejected command, never task success |
| T30 | Scheduler.finish mutates status then raises; state receipt rollback succeeds | Scheduler snapshot mismatch blocks compensation success and outer operation finalization |

## 15. Acceptance criteria

C05 may be marked complete only when:
- all current readers use the same canonical validators and policy;
- all durable row/event families are cross-validated;
- abort/retry semantics are identical across every inspector;
- no recovery path replays external work;
- no local bookkeeping is presented as external truth;
- preview/confirm is stale-safe, append-only, transactional and idempotent;
- all required adversarial tests pass;
- full pytest suite passes in CI;
- documentation distinguishes source-verified guarantees from assumptions and untested limits.

**Current status:** this contract is design-only. No runtime implementation has been changed for C05.


## 16. Autonomy and notification policy

C05 must preserve autonomous operation without hiding critical uncertainty.

- A `CLEAN_BOOKKEEPING` inspection requires no operator prompt.
- A deterministic APPLIED bookkeeping finalization may run automatically only through a dedicated internal mutation step after the complete read-only validator returns no blocking findings and proves the checkpoint/revision/owner invariants. Before writing, it must begin `BEGIN IMMEDIATE`, re-read the current cycle/checkpoint, and recompute generation, revision, journal head sequence/hash, operation kind/state, owner snapshots and all validator results under that same transaction. For `kind == ingest_result`, `accepted` must be present as strict JSON `true`; `false`, missing or malformed values refuse finalization. For every non-ingest kind, `accepted` must be absent; its presence is `UNEXPECTED_ACCEPTED_FIELD`, and its absence is not a failure. The operation kind must be bound to the inspected candidate and validated under §8.2. These values must match the inspected candidate; otherwise return `STALE_FINALIZATION_CANDIDATE` with zero writes. It must append its own operation/journal marker and be reported as `BOOKKEEPING_FINALIZED`.
- `inspect_cycle()` and `preview_resolution()` remain strictly read-only.
- Non-critical findings may remain in the local review queue with bounded retries/deferral; do not interrupt the user for routine bookkeeping.
- Critical integrity failures, unresolved external outcomes that block a requested action, stale/contradictory records, or any decision that requires human interpretation may be surfaced for explicit review.
- No user confirmation is needed for deterministic bookkeeping already proven safe by the policy gate. Human confirmation is required for ambiguous or non-deterministic decisions.
- An automatic bookkeeping finalization never resumes a worker, retries external work, or marks claims supported.

## 17. Retry identity and idempotency clarification

For a compensated result-ingestion abort:
- the prior outer operation remains a durable completed/rejected command record;
- a retry uses a **new** outer `op_id`;
- the task_id, agent_id and canonical result digest must match the verified durable result being re-ingested;
- the inner result-commit state machine may open a new attempt only after the previous attempt is strictly COMPENSATED_ABORT;
- the worker is never invoked again;
- reuse of the previous committed op_id returns its stored result and cannot create another attempt.

Add tests proving same-op-id replay returns the cached outcome, a new op_id can re-ingest the same result only after strict compensation, and no worker/tool callback is invoked.


## 18. Additional adversarial edge cases from independent review

These cases extend T01–T30; they do not replace them. The current matrix contains T01–T62.

| ID | Scenario | Required outcome |
|---|---|---|
| T31 | Historical compensation_succeeded=true without a versioned per-owner proof | UNRESOLVED_ABORT; no retry and no T29 classification |
| T32 | op_id equals task_id in a legacy shared envelope-key map | No cross-family key collision; terminal cannot remove another envelope; otherwise blocker |
| T33 | Human-readable reason contains needs_reconciliation or compensation succeeded as a substring | No state decision from text; explicit typed fields/proofs control commit and compensation |
| T34 | Unknown event type with an otherwise valid journal hash chain | RECOVERY_REFUSED; unknown event is not silently ignored |
| T35 | Evidence row recorded_seq points to a different event while row-local checksum is valid | EVIDENCE_HISTORY_INVALID |
| T36 | Proposal is expired at confirmation boundary, using trusted server clock (including exact equality) | STALE_PROPOSAL; zero writes |
| T37 | Client tampers with proposal write-set/event list | Server recomputes write set from typed request and policy; tampering rejected, no unauthorized writes |
| T38 | Same idempotency key is presented in a different cycle | No cross-cycle result reuse; reject as unknown/stale/conflict without reading or mutating the other cycle's decision |
| T39 | Outer ABORTED while inner result marker is absent/PREPARED because abort-marker append failed | REVIEW_REQUIRED; retain the dangling inner state; never infer compensation or replay worker |
| T40 | Reopen database after scheduler mutation-then-raise and state rollback; reconstruct scheduler from checkpoint | Reconstructed scheduler does not prove compensation; durable owner proof absent means UNRESOLVED_ABORT |
| T41 | Duplicate result-commit terminal marker after a valid prepare+terminal sequence | DUPLICATE_TERMINAL; terminal without any prepare remains TERMINAL_WITHOUT_PREPARE; all inspectors agree |
| T42 | Owner-specific version-1 proof schema: invalid proof_version/type, extra/unknown owner key, owner_type mismatch, invalid snapshot_source, invalid cycle_state revision transition, or any scheduler revision field → `RECOVERY_REFUSED`; missing prepare baseline/owner, false restored, producer-supplied after digest, digest mismatch, unavailable live API/lock or reconstructed snapshot → `UNRESOLVED_ABORT`; no retry/T29. Positive fixture binds exact cycle_state and scheduler baselines in prepare marker; scheduler has no revision fields |
| T43 | Apply cross-protocol matrix to a non-`ingest_result` operation kind | Normal operation validated without inner envelope; any attached result envelope yields RESULT_ENVELOPE_OPERATION_MISMATCH |
| T44 | `APPLIED × COMMITTED` with accepted=False, missing or non-boolean accepted | RECOVERY_REFUSED; zero finalization writes |
| T45 | C05 inspection/ATTACH_EVIDENCE receives apparently independent receipt or acknowledgement | `external_outcome_status` remains UNKNOWN |
| T46 | Automatic finalization races after inspection with generation/revision/journal-head change | `STALE_FINALIZATION_CANDIDATE`; zero writes |
| T47 | Proposal confirmation uses client clock ahead/behind or exactly at expiry | Trusted server clock decides; `server_now >= expires_at` is STALE_PROPOSAL |
| T48 | Compute request digest in two validators | Both call the same canonical `_canonical` serialization and `LocalEventStore.request_hash`; no independent digest algorithm |
| T49 | Attempt to self-certify compensation, apply a shared numeric revision, omit scheduler counter/assignment IDs, or use a reconstructed snapshot | Prepare marker fixes both owner baselines; cycle_state uses checkpoint-content digest excluding runtime revision plus typed 0/+2 call-receipt rule; scheduler uses versioned compensation_snapshot/restore_compensation_snapshot covering tasks, task_specs_digest, _assignment_ids, _counter and max_parallel, with exact post-restore digest; complete cycle_state/scheduler/budget lock closure and same abort write transaction required |
| T50 | Cycle has otherwise clean records but one operation is PREPARED × absent/PREPARED, or a batch finalization partially succeeds | Emit CYCLE_HAS_IN_PROGRESS_OPERATION or PARTIAL_FINALIZATION; cycle-level CLEAN is forbidden |
| T51 | Automatic finalization for non-ingest APPLIED operation has no accepted field; compare with ingest_result | Non-ingest absent accepted field is valid; presence is UNEXPECTED_ACCEPTED_FIELD; ingest_result requires strict accepted=True |
| T52 | Unknown or contradictory finding-code policy entry | Closed registry: each code has one classification; unknown code defaults only to RECOVERY_REFUSED; cross-protocol refusal/review codes remain disjoint |
| T53 | Client supplies/extends expiry, expiry type is malformed, or alternate/client clock is used | Reject any client expiry/TTL field as `MALFORMED_PROPOSAL_EXPIRY`; server persists `sqlite_now + SERVER_POLICY_TTL_SECONDS` using one SQLite timestamp in the proposal transaction. Confirm uses one SQLite timestamp in its own `BEGIN IMMEDIATE`; strict non-bool integer epoch seconds; equality is stale; no other clock is consulted |
| T54 | Concurrent calls target every CognitiveStateManager mutation/read API while result-ingestion compensation holds the cycle_state lock | All listed APIs serialize on the same lock; no unreceipted state/revision change or mixed snapshot is possible; any bypass leaves UNRESOLVED_ABORT |
| T55 | Concurrent direct BudgetManager consume/refund, snapshot/read, or public usage/limits rebinding occurs while compensation holds scheduler/budget locks | All BudgetManager APIs serialize on the dedicated budget lock; mutable usage is not externally writable; object identity and full limits/usage snapshot remain unchanged; reverse lock acquisition is rejected/tested for deadlock; any bypass/change leaves UNRESOLVED_ABORT |
| T56 | Enable owner locks around the existing nested scheduler/BudgetManager call graph | Use reentrant mutexes or locked internal helpers; ready_tasks/dependency_ready/_refresh_blocked, scheduler mutators and BudgetManager.consume/check complete without self-deadlock under bounded timeout |
| T57 | Attempt direct scheduler.max_parallel assignment or scheduler.budget rebinding while a compensation lease is active | Configuration is read-only/immutable for C05; unauthorized rebinding is rejected, any permitted reconfiguration serializes under scheduler lock and is unavailable during the lease; budget identity remains fixed, otherwise UNRESOLVED_ABORT |
| T58 | Instrument CycleRuntime.ingest_result across outer prepare, inner prepare/terminal, owner mutation, checkpoint persistence and outer terminal write | Owner/dependency lease is acquired before the first SQLite write and remains held through the outer commit/abort; no SQLite transaction precedes owner locks and no lock is acquired while SQLite is held |
| T59 | Change lifecycle, task status/assignment, duplicate receipt, dispatch parity or budget identity immediately before the lease is acquired | All preconditions are revalidated from the same locked snapshots before inner prepare/mutation; stale input receives typed refusal with zero owner mutation and no worker replay |
| T60 | Construct CycleRuntime with a runtime-level BudgetManager when scheduler has none; then attempt second bind/replacement after initialization | One-time bind_budget_once succeeds only before task registration/runtime use; CycleRuntime uses this API; later bind/rebind is rejected and the read-only budget property preserves object identity |
| T61 | Attempt to rebind CycleRuntime state/scheduler/store/journal/budget/evidence/validator/agents/coordinators during an active lease; construct with scheduler-only budget; supply a validator without runtime.evidence; supply a validator bound to a different EvidenceStore; rebind validator.store | Runtime collaborator references and EvidenceValidator.store remain read-only and identity-stable; validator.store is exactly runtime.evidence; runtime and scheduler resolve to the same canonical BudgetManager; any mismatch/ref swap is rejected before writes and cannot write through an unleased owner/store |

| T62 | Two independent processes and duplicate same-process runtimes target the same canonical database/cycle; owner process exits; successor and closed-runtime paths are exercised | Runtime-lifetime OS lease plus process-local registry exclude all duplicates before budget binding/outer prepare/owner mutation; process death releases OS lock; successor must recover successfully before mutation; close() is idempotent and permanently disables mutation; aliases resolve to one lock identity; unsupported/uncertain lock fails closed |

Historical records with legacy boolean compensation flags are untrusted regardless of their truth value. Migration must preserve them as historical observations, not synthesize per-owner proof. A successful current implementation must never infer an owner restoration from a post-restart scheduler reconstruction because that reconstruction may have discarded the divergent live state.

## 19. Explicit status boundary

ready_for_operator_review is a compatibility/display field only. It may be true only when the canonical result is CLEAN_BOOKKEEPING and the scan is complete; it never authorizes resume, worker execution, external retry or claim promotion. Adapters must set it false for every other classification, including BOOKKEEPING_FINALIZATION_CANDIDATE, REVIEW_REQUIRED, RECOVERY_REFUSED and INCOMPLETE_SCAN.

external_outcome_status is always UNKNOWN in every C05 inspection and response. C05 never changes it to KNOWN, including after operator acknowledgement, local receipt attachment, `ATTACH_EVIDENCE`, or local result ingestion. Any future independent evidence verifier is a separate contract and implementation outside C05; its result must not be represented as a C05 mutation.
