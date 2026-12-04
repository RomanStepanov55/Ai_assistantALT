# ACA 2.0 — C05 External Adversarial Review Packet

**Purpose:** provide a complete, branch-specific review package. This packet directly addresses the previous review's access failure: ACA 2.0 work is not on the repository default branch.

## 1. Exact target

- Public repository: https://github.com/RomanStepanov55/Ai_assistantALT
- Default branch: `main`
- **Review branch: `brain-v2`**
- Latest Grok-reviewed runtime/test snapshot: `8e24cffb3c609056f6e46b9d0fe4488c9303cf97`
- Exact revised documentation snapshot for this review packet: `122cdd5bf9c1704a669892e2f2adc8b2a72c5ce6` (the packet update itself follows in the next commit)
- Branch tree: https://github.com/RomanStepanov55/Ai_assistantALT/tree/brain-v2
- Runtime and test files are unchanged from the reviewed snapshot; all subsequent changes through the documentation snapshot above are documentation-only. The compare from `3cd6ded` through this snapshot contains no changes outside `docs/`.

A search limited to `main` is the wrong target. Open the branch-specific links in this packet. The repository is public; no connected-account access is required.

## 2. Read these documents first

1. [C05 Source and Policy Audit](ACA2_C05_SOURCE_POLICY_AUDIT_2026-12-03.md) — source-confirmed findings, positive guarantees and policy decisions.
2. [C05 Recovery Integrity Contract](ACA2_C05_RECOVERY_INTEGRITY_CONTRACT_2026-12-03.md) — proposed unified contract, state machines, validators, resolution policy and acceptance matrix.
3. [Mission 5 Operator Reconciliation Design](ACA2_MISSION_5_OPERATOR_RECONCILIATION_DESIGN_2026-12-02.md) — original design baseline.
4. [C00 Source Audit](ACA2_C00_SOURCE_AUDIT_WORKING_REPORT_2026-12-02.md) — prior source observations and test-baseline context.

The C05 audit and contract are design-only. No C05 runtime implementation has been made.

## 3. Source files — open the branch-specific versions

| File | Review focus |
|---|---|
| [brain/recovery_manager.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/recovery_manager.py#L1) | Legacy checkpoint reader, replay allowlist, shallow operation/result envelope tracking |
| [brain/recovery_audit.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/recovery_audit.py#L1) | Default RecoveryManager selection, audit composition, cycle/snapshot identity binding |
| [brain/cycle_runtime.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/cycle_runtime.py#L144) | Runtime protocol; inspect `_run` around lines 250–320, `ingest_result` around 630–675, `_validate_snapshot` around 816–955, `recover` around 956–1245 |
| [brain/local_event_store.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/local_event_store.py#L1) | Operation protocol, request hash, evidence rows/markers, legacy/runtime checkpoints, transactions and checksums |
| [brain/journal_integrity.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/journal_integrity.py#L1) | Operation row/journal reconciliation and result-commit retry semantics |
| [brain/journal_commit_inspector.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/journal_commit_inspector.py#L1) | Separate result-commit state machine and retry disagreement |
| [brain/result_ingestion.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/result_ingestion.py#L1) | Receipt update, scheduler finish, rollback and compensation flag |
| [brain/task_orchestrator.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/task_orchestrator.py#L200) | Scheduler finish mutation order, allocator state, budget reference and lock coverage |
| [brain/budget_manager.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/budget_manager.py#L1) | Independent budget mutation/read APIs, mutable usage and limits binding |
| [brain/runtime_reconciliation.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/runtime_reconciliation.py#L1) | Durable checkpoint/evidence reconciliation |
| [brain/evidence_store.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/evidence_store.py#L1) | Evidence status-transition policy |
| [brain/contracts.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/contracts.py#L90) | Checkpoint and evidence contract validation |
| [brain/result_commit_inspector.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/result_commit_inspector.py#L1) | Receipt/scheduler status validation |

## 4. Relevant tests

- [tests/test_recovery_audit.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_recovery_audit.py)
- [tests/test_recovery_manager.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_recovery_manager.py)
- [tests/test_journal_commit_inspector.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_journal_commit_inspector.py)
- [tests/test_result_ingestion_compensation.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_result_ingestion_compensation.py)
- [tests/test_runtime_faults.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_runtime_faults.py)
- [tests/test_runtime_adversarial.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_runtime_adversarial.py)
- [tests/test_runtime_durability.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_runtime_durability.py)
- [tests/test_runtime_reconciliation.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_runtime_reconciliation.py)
- [tests/test_local_event_store.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_local_event_store.py)

The current full suite passed on the same runtime/test snapshot: [GitHub Actions run 3](https://github.com/RomanStepanov55/Ai_assistantALT/actions/runs/47071511638), `python -m pytest tests/ -x -q`, Python 3.12.16, pytest 9.2.0, **672 passed in 13.65s**. Later commits in the current branch changed docs/README only, not runtime or test code.

## 5. Main questions for the independent reviewer

1. Are the source findings in the C05 audit accurate and complete? Correct any mistaken interpretation with exact source evidence.
2. Does the proposed contract bind every operation row, journal marker, result-commit envelope, evidence record and checkpoint to the same durable identity?
3. Is the two-level operation/result-commit state machine correct, especially the case where a rejected but fully compensated result-ingestion command has an outer COMMITTED operation record and an inner compensated-abort envelope?
4. Is `compensation_succeeded` correctly defined as all local owners restored, rather than only receipt rollback succeeding?
5. Does any permitted retry risk rerunning a worker or external action? Retry must mean local re-ingestion of the same verified durable result only.
6. Are there malformed data paths that still escape as exceptions or are coerced into ordinary FAILED status?
7. Are the preview/confirm transaction, stale-proposal binding, idempotency and concurrency rules sufficient?
8. Are any policy mappings too permissive or internally contradictory?
9. Are there missing adversarial tests beyond the 55 cases in the current contract?
10. Which claims are confirmed source defects, test gaps, potential risks, or not defects?

## 6. Required output format

For each finding:
- severity;
- classification: CONFIRMED SOURCE DEFECT / CONTRACT GAP / TEST GAP / POTENTIAL RISK / NOT A DEFECT;
- exact file and line range;
- minimal reproducible scenario or reason it cannot be reproduced;
- expected fail-closed result;
- whether the contract already covers it;
- minimal correction to the contract or test matrix.

Finish with one verdict: ACCEPT, ACCEPT WITH CONDITIONS, or REJECT. Do not write implementation code or modify the repository. Do not infer missing modules or invent test outcomes.

## 7. Safety and scope

- No external work replay, worker retry, tool execution or network call from recovery.
- No local bookkeeping is proof of external success.
- No arbitrary SQL or state patch.
- No generated-code execution.
- No main-branch changes.
- No claim that C05 is implemented or recovery is production-safe.


## 8. Latest C05 audit refinement

The current C05 source audit and contract include findings C05-SRC-15–26 and a 55-case test matrix. In particular:
- scheduler finish can mutate before an exception; receipt-only rollback is not aggregate compensation;
- scheduler task state is reconstructed from dispatch records, so an unverified partial scheduler mutation can be lost from the durable checkpoint;
- result-commit envelopes must link to the outer `ingest_result` operation via op_id/request/result digests;
- outer operation COMMITTED can mean a durably recorded rejected command, not task success.

Re-read the latest C05 audit and contract at the branch head before issuing a verdict.


## 9. Contract refinement — autonomy and retry identity

The latest contract explicitly states:
- clean inspections do not prompt the owner;
- deterministic bookkeeping finalization may occur through a separate internal policy-gated mutation after complete validation;
- ambiguous/critical cases require owner review;
- compensated result re-ingestion uses a new outer op_id and the same verified durable result digest;
- reuse of the prior committed op_id returns cached outcome;
- worker/external work is never replayed.


## 10. C05 test implementation plan

[Open the C05 adversarial test implementation plan](ACA2_C05_TEST_IMPLEMENTATION_PLAN_2026-12-03.md). It maps the contract's 55 cases to proposed pytest modules, fixtures, raw-database mutation tests, crash/multiprocess scenarios and existing test modules to extend. This plan is not implemented; the existing 672-test suite is only the baseline.


## 11. Second CI confirmation

The full suite also passed after the C05 audit/contract updates: [GitHub Actions run 38](https://github.com/RomanStepanov55/Ai_assistantALT/actions/runs/47072915415), commit `89f6827850257126df70198dc23653c424427c68`, **672 passed in 8.09s**. No runtime or test files changed after this passing run; subsequent changes were docs/packet updates.


## 12. Fourth independent review and latest reconciliation

The latest Grok review rechecked brain-v2 at `8e24cffb3c609056f6e46b9d0fe4488c9303cf97`. The reviewer confirms that snapshot `6fd657f23cf8defd6fe6f65f89cdef8e482a325a` is included in that HEAD, only the review packet changed afterward, the diff from `3cd6ded` outside docs/ is empty, and tests were not run. Verdict: **ACCEPT WITH CONDITIONS**. Three remaining gaps were identified and are now addressed in the revised documentation snapshot `6ed7bcd20feee056bb6054fb5662ade137b43380`.

### 12.1 Owner-specific compensation proof — critical review focus

The previous common 0/+2 rule was not implementable for both existing owners. Source inspection confirms:
- `CognitiveStateManager.snapshot()` returns `StateSnapshot(checkpoint, revision)`; each successful `update_state()` increments the runtime revision once. `CycleCheckpoint.revision` is a different schema-version field.
- `AgentScheduler.snapshot()` returns task status/assignment/outcome records and exposes no revision. `restore_from_snapshot()` is its existing validated restore API.
- Neither owner currently exposes the required shared mutex. SQLite transaction locking does not lock these in-memory owners.

The contract now defines separate proof rules. For cycle_state, digest the checkpoint content excluding the separate runtime revision; accept only no successful forward update_state call with delta 0, or exactly one successful forward call plus one successful rollback call with delta +2, exact restored digest and typed call receipts. For scheduler, do not invent a revision. The source audit now records this as C05-SRC-24. The prior `snapshot()`/`restore_from_snapshot()` pair is insufficient: `snapshot()` omits `_counter` and `_assignment_ids`, while `release()` removes an assignment ID but leaves `_counter` monotonic and `restore_from_snapshot()` recomputes `_counter` from remaining IDs. Releasing the highest ID and restoring can therefore reissue that ID. The revised contract requires versioned `compensation_snapshot()`/`restore_compensation_snapshot()` covering task records, task_specs_digest, exact assignment-ID set, `_counter` and `max_parallel`, followed by a fresh full-snapshot digest check. The referenced BudgetManager must remain unchanged during ingest_result compensation; future budget mutation needs a separate owner proof. T49 includes the released-highest-ID regression fixture. The prepare marker also persists full canonical before-snapshot payloads and validator-computed digests; the abort marker stores live validator-observed after-snapshot payloads and computed digests. Reopen may verify those stored bytes but cannot create proof from reconstructed owners.

A proposed adapter mutex for each owner must cover every relevant read and mutation, in fixed acquisition order cycle_state then scheduler, from prepare baseline capture through durable prepare, mutation/rollback, live post-compensation snapshots and abort append. The global order is owner mutexes first, then SQLite transaction; no path may hold SQLite while waiting for an owner mutex. The prepare marker is committed before owner mutation. The post-compensation snapshots and abort append occur in one `BEGIN IMMEDIATE` transaction while both owner locks remain held. If any relevant mutator can bypass the shared lock, compensation is unprovable and remains UNRESOLVED_ABORT. These mutexes and proof APIs are not present in the current runtime; this is a future implementation prerequisite, not a claim about existing behavior.

### 12.2 Finding-code and T28 exactness

The registry now separates `INCOMPLETE_SCAN` from `REVIEW_REQUIRED` and gives each code one classification. `MISSING_NONTERMINAL_MARKER` is reserved for T05 and cannot be used in T28. Contract §9.1 contains a normative exact code for every outer × inner matrix cell: review cells use `OUTER_INNER_STATE_INCOMPLETE`; refusal cells use `CROSS_PROTOCOL_STATE_MISMATCH`, except the dedicated malformed-accepted and duplicate-prepare codes; open PREPARED pairs emit `CYCLE_HAS_IN_PROGRESS_OPERATION` at cycle aggregation. T28 rejects alternative codes.

### 12.3 Server-generated expiry

Preview now generates and persists `expires_at_utc_epoch_seconds = preview_sqlite_now + SERVER_POLICY_TTL_SECONDS` using one SQLite timestamp in the proposal-store transaction. Client expiry/TTL fields are rejected as `MALFORMED_PROPOSAL_EXPIRY`; they cannot choose or extend the deadline. Confirmation independently obtains one SQLite timestamp inside `BEGIN IMMEDIATE`; equality is stale. T53 covers issuance and confirmation.

The detailed plan updates T28, T42, T49, T52 and T53 and maps T49/T53 to their actual source owners/transactions. These are documentation changes only. No C05 runtime or test implementation changed; no tests were run for this revision. The old **672 passed** result belongs to an earlier GitHub Actions baseline and is not evidence for this revision.

## 13. Required decision for this review

Re-review the exact documentation snapshot `9b89394c70e8bee5f7c7d059e86482b2fb751d61` and source files `brain/cognitive_state_manager.py`, `brain/task_orchestrator.py`, and `brain/result_ingestion.py`. Do not modify the repository or implement code. In particular:
1. Confirm or reject the owner-specific cycle_state revision rule and the exclusion of runtime revision from its content digest.
2. Confirm whether the proposed versioned compensation_snapshot()/restore_compensation_snapshot() API captures all scheduler state, especially `_counter` and `_assignment_ids`; review the released-highest-ID scenario and identify any other omitted future-behavior state. Verify that full before/after owner snapshot payloads are durably bound to prepare/abort markers without allowing post-reopen reconstruction to create proof.
3. Assess whether the proposed per-owner mutex boundary can actually cover every mutation path; identify any bypass or lock-order/deadlock issue.
4. Check that the prepare marker is durably committed before mutation and that the post-compensation live snapshots plus abort append share one `BEGIN IMMEDIATE` transaction while owner locks remain held.
5. Verify the one-code-per-cell T28 table against §8.3 and the single-classification registry.
6. Verify preview-generated expiry cannot be chosen or extended by the client and that T53 checks both issuance and confirmation.
7. Check that T42/T49/T52/T53 fixtures, exact oracles and source/test ownership agree across contract and plan.

Report each remaining issue with severity, classification, exact section/source, concrete scenario, why the current rule is insufficient, and minimal correction. Distinguish contract gaps, current source facts, test gaps and potential risks. Do not claim tests passed. Finish with one verdict: ACCEPT / ACCEPT WITH CONDITIONS / REJECT. C05 remains NOT FROZEN until this independent review accepts the contract.

`main` remains untouched.


## 14. Fifth review target — complete owner/dependency lock closure

The exact documentation target for this review is commit bfb8e35f0e982b8056f9b4e51dcbf2c5d1435138 on brain-v2. Since the prior reviewed runtime/test snapshot 8e24cffb3c609056f6e46b9d0fe4488c9303cf97, the intervening changes are documentation-only. The current review packet update itself follows the target snapshot.

Two additional source-level conditions are now recorded as C05-SRC-25 and C05-SRC-26, and the formal matrix/test plan is extended through T62:

1. **C05-SRC-25 — CognitiveStateManager lock closure.** The current manager exposes five mutators: update_state, set_step_lists, set_evidence_ids, transition and replace_budget_snapshot. Its observation surfaces are status, revision, checkpoint and snapshot. Confirm the contract requires one shared cycle_state mutex across every listed method, not merely update_state call receipts; verify the test plan T54 exercises concurrent attempts on each surface and prevents mixed snapshots or unreceipted revision changes.
2. **C05-SRC-26 — BudgetManager lock closure.** The current BudgetManager exposes consume/refund mutations, read APIs remaining/check/snapshot, a public mutable usage dataclass and rebindable limits attribute. Direct calls bypass the scheduler mutex. Confirm the proposed dedicated budget mutex serializes all APIs, external mutable references/rebinding are prevented, scheduler budget-object identity and full limits/usage snapshot remain unchanged, and the global order cycle_state → scheduler → budget → SQLite is deadlock-safe. Verify T55 covers direct concurrent calls, mutation bypasses, and lock-order stress.

Re-read the exact source at the branch:
- brain/cognitive_state_manager.py
- brain/task_orchestrator.py
- brain/budget_manager.py
- brain/result_ingestion.py

Required review:
- Is the complete public mutation/read surface enumerated for both state and scheduler owners?
- Is BudgetManager correctly treated as a separately locked dependency rather than implicitly protected by scheduler lock?
- Does the public mutable BudgetUsage/limits surface require stronger encapsulation than the current wording specifies?
- Can any caller mutate or rebind scheduler.max_parallel or scheduler.budget without the scheduler lock?
- Is the fixed lock order compatible with AgentScheduler.assign() calling BudgetManager.check()/consume(), and can any reverse order cause deadlock?
- Are prepare durability, owner/dependency locks, live post-compensation snapshots and abort append still correctly ordered?
- Do T49, T54 and T55 have concrete fixtures, exact oracles and correct test ownership?
- Are all T01–T62 IDs present in both contract and plan, with no stale “53 cases” references?
- Identify any remaining unprotected state, public attribute or bypass path.

Do not modify code or the repository. Distinguish source facts, contract gaps, test gaps and potential risks. Finish with one verdict: ACCEPT, ACCEPT WITH CONDITIONS or REJECT. C05 remains NOT FROZEN until this independent review accepts the contract.


The latest nested-lock review condition is C05-SRC-27. The current scheduler call graph nests ready_tasks → dependency_ready → _refresh_blocked and assign/finish/cancel/status → _refresh_blocked; BudgetManager.consume → check. A plain non-reentrant lock around each public method would self-deadlock. Confirm the contract's RLock-or-private-locked-helper requirement and T56's bounded-timeout coverage. Distinguish this potential implementation deadlock from a current runtime defect; no mutex implementation or deadlock reproduction exists.


## 15. Sixth source condition — immutable scheduler configuration

C05-SRC-28 identifies `AgentScheduler.max_parallel` and `.budget` as public, directly rebindable attributes in the current source. Verify the contract and T57 require these to be read-only/immutable for C05, or only changeable through scheduler-lock-aware APIs unavailable during a compensation lease. Confirm a direct budget-object swap cannot race the identity/snapshot proof, `max_parallel` cannot change under the slot guard, and task_specs_digest remains fixed under the scheduler lock. Review exact source `brain/task_orchestrator.py` lines 73–84 and relevant uses in `assign()`/snapshot restoration. No implementation exists; distinguish the source fact from a reproduced race.


## 16. Seventh source condition — outer-operation lock lease and TOCTOU

C05-SRC-29/30 require special attention. In current source, `CycleRuntime._run()` writes outer `operation_prepared` before calling the mutation callback; `CycleRuntime.ingest_result()` invokes `_run()` and the callback later calls `ingest_agent_result()`, which writes the inner result prepare. Therefore a lock acquired only inside `ingest_agent_result()` is too late. Verify the contract requires acquiring cycle_state → scheduler → budget locks before `_run()` and retaining the lease through inner terminal markers, outer apply, durable checkpoint persistence and outer commit/abort. Also verify all eligibility conditions are revalidated under the same lease from the canonical locked snapshots before inner prepare/mutation; pre-lock preflight must not authorize. T58/T59 must test ordering and TOCTOU races with zero-mutation refusal. Distinguish the current source ordering from a future corrected implementation.


## 17. Eighth source condition — preserve one-time runtime budget injection

C05-SRC-31: `CycleRuntime.__init__()` currently assigns `scheduler.budget = budget` when the scheduler has no budget. Verify the proposed read-only scheduler budget reference preserves this initialization path through a one-time `bind_budget_once()` API, called under scheduler lock before task registration/runtime use, and rejects all later replacement. Verify T60 covers both compatibility and post-initialization immutability. Do not recommend a fix that breaks the existing runtime constructor contract.


## 18. Ninth source condition — runtime API re-entry under the lease

C05-SRC-32: the outer owner lease is held while `CycleRuntime._run()` and `_persist_snapshot()` call state snapshot/revision, scheduler snapshot/configuration and BudgetManager.snapshot APIs. Verify the reentrant-lock/private-locked-helper requirement covers these runtime call paths, and T56 executes full CycleRuntime success and compensation paths under bounded timeouts. Isolated method tests are insufficient. No mutex implementation exists yet; do not describe this as a reproduced current deadlock.


## 19. Tenth source condition — runtime collaborator identity

C05-SRC-33: verify that `CycleRuntime.state`, `.scheduler`, `.store`, `.journal`, `.budget`, `.evidence`, `.validator`, `.agents` and `.coordinators` cannot be rebound during an active lease. A lease on one owner set is invalid if methods can be redirected to another object. Also verify the scheduler-only BudgetManager constructor path resolves to the same canonical runtime budget reference instead of leaving `CycleRuntime.budget=None`. T61 must test all reference swaps, both budget construction paths, and `_persist_snapshot()` identity. Distinguish public mutability source fact from any unexecuted race scenario.


## 20. Eleventh source condition — same-host multi-process runtime ownership

C05-SRC-34: verify that the per-object owner mutex proposal is not mistaken for cross-process exclusion. Each LocalEventStore opens a separate SQLite connection, and independent CycleRuntime instances have separate in-memory state/scheduler/budget objects. SQLite serializes individual writes but does not serialize owner mutations between _run() transaction boundaries. The contract now requires a local process ownership lease scoped to database/cycle, acquired before owner locks and before outer operation_prepared, automatically released on process termination, and followed by mandatory recovery/reconciliation before a successor runtime can mutate.

Review T62 in the contract and implementation plan. The test must use two real processes, independent owner graphs and separate SQLite connections to the same temporary database. It must prove the second runtime fails before outer prepare/owner mutation while the first owns the lease, process termination releases the lease, and the successor cannot mutate until it has recovered the latest durable checkpoint. No FakeStore or in-process mutex may stand in for the process lease. This condition is a confirmed gap in the proposed boundary; a competing-process corruption has not yet been reproduced. C05 remains NOT FROZEN.


### T62 lease lifecycle and same-process duplicate condition

The lease must be acquired during CycleRuntime construction before scheduler budget binding or any owner/SQLite mutation and held until explicit idempotent close()/context-manager exit; close permanently disables mutation. A process-local registry must reject duplicate runtime objects in the same process in addition to the cross-process OS lock. Process termination releases the OS lock. A successor must recover/reconcile an existing durable checkpoint before mutation. Test both duplicate same-process construction and separate-process exclusion; do not rely on GC finalizers, PID text or deleting lock files.


### T62 lease lifecycle correction (2026-12-03)

The contract now matches the source audit and implementation plan: acquire the runtime-lifetime lease during CycleRuntime construction before budget binding or any owner/SQLite mutation; hold until explicit idempotent close()/context-manager exit; permanently disable mutation after close; combine a real OS-level cross-process lock with a process-local duplicate-runtime registry; canonicalize database path plus cycle identity; treat PID/file metadata as non-authoritative; fail closed on unsupported or uncertain locking; and require successful recovery before a successor mutates. T62 must test same-process duplicates, separate-process exclusion, process-death release, alias identity, recovery gate and closed-runtime behavior. This is a specification clarification only; runtime/tests remain unchanged and C05 is NOT FROZEN pending independent review.

## 21. Twelfth source condition — rejected preflight result without inner envelope

C05-SRC-35: inspect the actual CycleRuntime.ingest_result() adapter, not only the pure result-commit state-machine validator. Several ordinary refusals returned by ingest_agent_result() (duplicate result, unregistered agent, assignment mismatch or missing dispatch record) occur before the inner result_commit_prepared marker. The current outer adapter can still persist and commit accepted=False because needs_reconciliation is inferred from reason-string substrings. That produces the forbidden COMMITTED (accepted=False) × absent pair, which contract §8.3 classifies as RECOVERY_REFUSED.

Review the new T28 adapter fixtures and require a typed outcome policy. A pre-inner-prepare refusal must not be reported as a clean committed rejected command without the required inner outcome proof; zero owner mutation must remain guaranteed. Do not infer compensation from a refusal or a human-readable reason. No runtime/test implementation exists for this condition yet; C05 remains NOT FROZEN.


## 22. Twelfth review target — final C05 matrix and process-lease ordering

The exact contract/test-plan target for this independent review is commit `cd520282a19cb18cbccff3da910e6de4469202b4` on `brain-v2`. This target includes the current T01–T62 matrix, the complete T49–T62 lock/lifecycle design, the tightened T28 adapter oracle for C05-SRC-35, the T62 lifecycle/caller migration, canonical SQLite file identity and recovery-owner adoption requirements. Review the current contract, test plan and source audit at this exact commit; do not use the historical `0126610` target or a stale T28 snapshot from `50f7b93`.

Since the prior packet snapshot, the implementation plan explicitly requires:
- T49: T62's runtime-lifetime process lease is already held before acquiring cycle_state → scheduler → budget owner/dependency locks and capturing compensation baselines.
- T55: direct BudgetManager concurrency/bypass tests execute under the full process_runtime_lease → cycle_state → scheduler → budget → SQLite order.
- T58: the runtime-lifetime process lease and owner/dependency locks are established before the outer `operation_prepared` write and retained through the outer terminal write.

Review C05-SRC-35 and T28 at the actual `CycleRuntime.ingest_result()` adapter boundary. Ordinary pre-mutation refusals (duplicate result, unregistered agent, assignment/dispatch mismatch or missing dispatch record) can occur before the inner `result_commit_prepared` marker. Determine whether the outer adapter can durably commit `accepted=False` without the required inner envelope, and verify that the exact T28 fixtures force the §8.3 classification to `RECOVERY_REFUSED` without owner mutation or reason-string inference. Require a typed outcome policy; do not infer a clean rejected-command commit from a human-readable reason.

Re-review the complete T01–T62 matrix, with special attention to T49–T62, T28, and the complete global lock order. Confirm that T62 acquires the OS-level/process-local runtime-lifetime lease during successful construction before budget binding or cycle-scoped owner/SQLite mutation; excludes duplicates by opened-file identity plus cycle_id; treats relative/absolute, symlink and hard-link aliases as the same database; detects path replacement; rejects :memory:; is released by explicit idempotent close/context exit or process termination; permanently disables mutation after close; and gates successor mutation on adoption of the exact recovered owner graph. Confirm exception-safe construction, in-flight close serialization, caller-owned collaborator lifetime, deterministic migration of all runtime/test callsites, fail-closed unsupported/uncertain lock ownership, and that PID/lock-file metadata is not ownership proof.

Check for stale statements that describe the current matrix as ending at T48 or T53; older review history may retain those counts only when explicitly identified as historical snapshots. Verify the 672-pass result is described only as the pre-C05 repository baseline (GitHub Actions run 47273575486 at commit `aaa07080e8c19273d52cddcfcc72f4fd1e702698`), not as T01–T62 coverage or as a test run by the reviewer.

Do not modify code or the repository. Report every remaining issue with severity, classification, exact contract/plan/source location, concrete scenario, why the current rule is insufficient, and minimal correction. Distinguish current source facts, contract gaps, test gaps and potential risks. Do not claim C05 tests passed. Finish with one verdict: ACCEPT / ACCEPT WITH CONDITIONS / REJECT. C05 remains NOT FROZEN until this independent review accepts the exact target.


## 23. Additional T62 review conditions (SRC-36–SRC-39)

- **SRC-36:** verify the proposed close/context-manager lifecycle is migrated across every production and test construction site. The shared harness, same-process successor tests and subprocess recovery helper must close runtimes deterministically; closing the store alone does not release the runtime lease. Constructor failure must release an acquired lease, and close must not release while a protected operation is in flight.
- **SRC-37:** verify the chosen immutable database identity contract: strict canonical path plus `(st_dev, st_ino)`, hard-link aliases intentionally unified, path replacement rechecked before protected operations, and `:memory:` rejected for cross-process mode. Assess TOCTOU and platform assumptions; require fail-closed behavior if identity cannot be proved.
- **SRC-38:** verify the lease boundary honestly excludes LocalEventStore's earlier connection PRAGMAs/schema bootstrap, while still preceding the first cycle-scoped operation prepare, owner mutation, evidence/journal event or checkpoint write.
- **SRC-39:** verify `recover()` cannot grant write authority to a runtime still holding stale constructor-provided state/scheduler/evidence/budget. The resume path must construct from or atomically adopt the exact recovered owner graph, and a real post-recovery mutation must preserve all recovered task/assignment/evidence/budget fields.

These are design/source review requirements only. No C05 runtime/test implementation exists; no C05 test result may be claimed.


- **SRC-40 — implementation dependency order:** confirm the foundational T62 lease slice (database identity, process-local registry, OS lock, fail-closed/exception-safe acquisition, close lifecycle and caller migration) is explicitly scheduled before enabling T49, T55 and T58. The full T62 two-process/process-death/successor-recovery matrix remains the final acceptance gate. The plan must not leave dependent tests blocked on a lease scheduled after them.

- **SRC-41 — validator/evidence owner identity:** verify CycleRuntime rejects a validator bound to an EvidenceStore other than runtime.evidence; EvidenceValidator.store cannot be rebound; recovery adoption rebuilds/adopts the validator against the exact restored EvidenceStore. Test that validation and checkpoint persistence cannot consult different evidence stores.

- SRC-41 clarification: a supplied EvidenceValidator requires a non-None runtime EvidenceStore and `validator.store is runtime.evidence`; reject validator-without-evidence as well as a mismatched store. Recovery adoption must bind the validator to the adopted evidence object.

- T62 source mapping now explicitly includes `brain/evidence_validator.py`; recovery-owner adoption tests must cover the validator's nested EvidenceStore binding, not only the top-level runtime evidence reference.
