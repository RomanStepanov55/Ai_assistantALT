# ACA development-cycle ledger

This ledger records project work cycles as concise decision/outcome/change summaries. It is not a private reasoning transcript.

## Cycle 2026-11-30 — foundations and review

- Reviewed repository agent rules and current contracts/lifecycle/budget files on `brain-v2`.
- Archived pre-repository design history earlier in this development session.
- Added/hardened typed contracts, cycle lifecycle guard, bounded resource accounting, and cognitive state owner.
- Added in-memory provenance-aware evidence registry.
- Added criteria-based CompletionManager foundation.
- Safety/operational boundary: no generated-code auto execution; local-only; no legacy runtime wiring yet.
- Verification status: GitHub files reread after changes. Tests are authored but not executed in this environment.
- Remaining: integrated kernel wiring; persistence/event log; context engine; planning/scheduling/coordinators; claim-to-evidence binding; frozen evaluation/promotion gate; integration and test runs.

## Cycle 2026-11-30 — completion gate and ledger coverage

- Implemented `CompletionManager`: explicit criterion IDs/descriptions, evidence reference/status checks, optional result matching, and unresolved-criterion reporting.
- Added completion gate unit tests covering supported, unverified, missing evidence, empty criteria, and failed result.
- Re-read newly created source, test, and documentation files from GitHub after writes.
- Tests remain unexecuted; no claims of runtime integration or verified passing suite.
- Continue with: evidence-to-claim relationships, persistent event/checkpoint store, and safe integration seam design.

## Cycle 2026-11-30 — claim evidence validation

- Added deterministic validator for Claim-to-EvidenceStore refs and status aggregation.
- Missing refs are INCONCLUSIVE; empty evidence is UNVERIFIED; CONTRADICTED/EXPIRED block; all refs SUPPORTED is required for SUPPORTED.
- Expiry is evaluated against an explicit optional timestamp, keeping tests deterministic.
- Added validation report summaries for AgentResult claims.
- Tests and documentation added; files re-read from GitHub. No execution or runtime integration claimed.
- Next: durable local event/checkpoint persistence and restoration validation.

## Cycle 2026-11-30 — local journal and checkpoint storage

- Added explicit-path SQLite event journal, sequential event IDs, SHA-256 chain verification and cycle-scoped event retrieval.
- Added checkpoint storage anchored to the last cycle event; loading checks the anchor.
- Added tampering/linkage, ordering, filtering, validation and checkpoint tests.
- Re-read source, test, docs and ledger after writes. Tests were authored but not executed; no application replay/integration is claimed.
- Caveat: hash chaining detects accidental/unauthorized edits only when the verifier's expected chain is intact; it is not protection against a privileged database editor rewriting the chain.
- Hardened checkpoint loading to verify the complete journal before accepting a checkpoint; added a tampering-on-load test.
- Next: recovery/replay contracts and integration seam review, without wiring into runtime yet.

## Cycle 2026-11-30 — recovery/replay and audit correction

- Audited persistence/state code and found a malformed snapshot status assignment; fixed it before continuing.
- Added sequence-cursor event retrieval and conservative recovery from a validated checkpoint.
- Replay is limited to declared state events; unknown events fail closed and external work is never replayed.
- Interrupted EXECUTING/RECOVERING cycles are marked for reconciliation rather than blind re-execution.
- Added recovery tests and documentation; reread verification is pending, tests not executed locally.

## Cycle 2026-11-30 — Context Engine foundation

- Added bounded deterministic context ranking with term overlap, tags, kind, bounded priority/recency, approximate token budget, max item count and provenance preservation.
- Added duplicate-ID suppression and validation. Fixed zero-limit behavior and added regression test.
- Added tests/docs; files reread from GitHub after writes. Tests remain unexecuted locally.
- Caveat: token estimation is approximate (characters/4), not tokenizer-specific; no vector retrieval or runtime integration claimed.


## Cycle 2026-11-30 — Task Scheduler foundation

- Audited current contracts, budgets, context selection, lifecycle, completion gate and evidence registry before adding scheduling.
- Added validated task DAGs, dependency-cycle/unknown dependency rejection, priority-based ready selection, capability matching, 1–5 bounded slots, explicit reservation/start/finish/cancel and failure-block propagation.
- Assignment consumes step/call budget at the reservation boundary; budget rejection leaves task queued. No execution/retry/side effects are performed.
- Tests and docs added. Source files reread after GitHub writes; tests not run locally.
- Next: integration protocol and coordinator design, then persistent task state/checkpoint alignment.


## Cycle 2026-11-30 — Task scheduler foundation

- Implemented dependency-aware scheduler with task DAG validation, capability matching, priority ordering, explicit assignment/status transitions, bounded 1–5 slots, and assignment-boundary budget consumption.
- Added failure/cancellation dependency blocking and duplicate-assignment protection. No agents or external actions are executed by this module.
- Added scheduler tests and foundation documentation. Tests are authored but not run locally; GitHub reread verification follows.
- Limitations: in-memory assignment state only; no runtime integration or retry policy.


## Cycle 2026-11-30 — Agent protocol foundation

- Added declared agent registry with unique IDs, role/capability metadata, enablement and concurrency metadata.
- Added structured AgentResult boundary validation for identity/task matching, status vocabulary, claims and failure explanations, plus failure normalization.
- Added protocol tests and docs. No agent execution/model loading or runtime wiring.
- GitHub reread verification performed; tests remain unexecuted locally.


## Cycle 2026-11-30 — Coordinator registry and routing foundation

- Added declarative coordinator descriptors and deterministic task routing using capability coverage, enablement, priority, and stable ID tie-breaks.
- Routing failures are explicit; the registry does not dispatch work or execute agent code.
- Added routing tests and foundation documentation. GitHub reread verification follows; tests are not run locally.
- Remaining integration work: connect route decisions to scheduler/agent protocol under CycleController and budget/checkpoint governance.


## Cycle 2026-11-30 — Dispatch composition seam

- Added a bounded composition seam joining coordinator routing, enabled-agent capability selection, and scheduler reservation.
- Deterministically selects agent ID and delegates budget/slot/dependency authority to scheduler. Rejections are explicit and execution is not started.
- Added composition tests and documentation; test setup corrected to enqueue tasks first. Tests remain unexecuted locally.
- Limitation: coordinator-to-agent roster membership, agent concurrency limits, persistence and cycle-state transitions are not yet integrated.


## Cycle 2026-11-30 — cycle-aware dispatch composition

- Added a facade requiring DELEGATING lifecycle status before routing/reservation, recording successful assignment metadata into CognitiveStateManager using optimistic revision checks.
- Routing failures leave cycle state unchanged; state-write conflict after reservation triggers best-effort scheduler cancellation.
- Added tests/docs. GitHub reread verification performed; tests not run locally.
- Caveat: cancellation is compensating and not transactional; no agent execution, journal persistence, or legacy-runtime wiring.


## Cycle 2026-11-30 — agent result ingestion foundation

- Added bounded result ingestion requiring EXECUTING, a registered enabled agent, and a matching active assignment.
- Validates protocol payload before mutation; accepted result summaries are recorded in cycle state and EvidenceValidator reports are retained.
- Scheduler SUCCEEDED/FAILED is explicitly execution-status only, not claim truth; no evidence is created/upgraded automatically.
- Added tests/docs; files reread verification performed, tests not run locally.
- Caveat: state and scheduler updates are sequential, not transactional; durable journal integration remains outstanding.


## Cycle 2026-11-30 — event cursor API audit/fix

- Audited local journal cursor retrieval and found `events()` referenced `after_seq` without defining it in the signature, making retrieval fail.
- Added explicit validated `after_seq` cursor and optional cycle_id validation; added global and cycle-scoped cursor regression tests.
- Files reread from GitHub after writes. Tests authored, not run locally.


## Cycle 2026-11-30 — ingestion idempotency and execution barrier

- Result ingestion now rejects a second result for an already-recorded task before mutating state or scheduler. Added regression test.
- Added execution barrier reporting queued/active work and terminal outcomes. It is eligibility only: it does not advance lifecycle, imply truth, or bypass verification/completion criteria. Empty task sets are not eligible.
- Added barrier tests for active work, failed dependency propagation, empty scheduler, and wrong lifecycle state.
- GitHub read-back verification pending; tests have not been executed locally. Scheduler/state/journal transactional integration remains a known limitation.


## Cycle 2026-11-30 — verification entry and criteria composition

- Added a guarded entry into VERIFYING based on the scheduler execution barrier. It refuses empty or unfinished task sets and uses a state revision guard; it does not assert truth.
- Added criteria evaluation composition to reconstruct ingested result summaries and check explicit criteria against EvidenceStore via CompletionManager. Malformed summaries fail closed; evidence is not promoted.
- Added tests for barrier-to-lifecycle entry, revision conflict, supported/unverified criteria and malformed summaries.
- GitHub read-back verification pending; tests have not run locally. Reflection/completion transitions and transactional journal integration remain future work.


## Cycle 2026-11-30 — reflection entry seam

- Added a guarded VERIFYING-to-REFLECTING composition that evaluates explicit criteria and records a compact outcome summary, including unresolved criteria and refs.
- Unresolved criteria are retained as unresolved; reflection is not equivalent to completion. The facade neither promotes evidence nor marks COMPLETED.
- Added regression tests for met/unmet criteria, lifecycle gate and revision conflict.
- Tests authored, not run locally; state update and lifecycle transition remain sequential rather than transactional.


## Cycle 2026-11-30 — explicit cycle journal bridge

- Added a caller-invoked bridge for cycle checkpoints and typed journal events covering state patches, step lists, evidence IDs, budget snapshots and lifecycle transition intent.
- Added replay-oriented tests for journal bridge/checkpoint behavior.
- Bridge does not intercept mutations or promise transactional coupling; ordering/reconciliation remains caller responsibility. It avoids logging arbitrary agent output by default.
- Tests authored, not run locally; files verified by read-back.


## Cycle 2026-11-30 — CycleKernel integration seam

- Added a small kernel coordinating lifecycle transitions, optional budget snapshot access, and journal checkpoint refresh.
- Kernel fails closed after journal degradation; transition-intent/state/checkpoint ordering limitations documented explicitly.
- Added tests for checkpointed transitions, invalid-transition degradation, and journal-free operation.
- Tests authored, not run locally; kernel is not an autonomous task executor.


## Cycle 2026-11-30 — CycleTaskFlow composition
- Added task registration during PLANNING, capability-based dispatch reservation in DELEGATING, and scheduler start into EXECUTING.
- External execution is not provided. Sequential state/scheduler writes are not transactional.
- Tests authored, not run locally.


## Cycle 2026-11-30 — read-only consistency diagnostic
- Added diagnostics comparing state task specs, dispatch records, scheduler snapshot assignment/status and result IDs.
- Detects missing/extra task records, duplicate dispatch/result entries and assignment/agent mismatches; read-only, no repair or truth inference.
- Tests authored, not executed.


## Cycle 2026-11-30 — consistency diagnostic hardening
- Extended diagnostics to flag orphan dispatch/result records, malformed scheduler/result records, and result records associated with non-terminal scheduler tasks.
- Active ASSIGNED/RUNNING status lag remains tolerated; terminal divergence is reported.
- Added regression tests. GitHub read-back verification pending; tests not executed locally.


## Cycle 2026-11-30 — reconciliation planning foundation
- Added a pure read-only planner mapping structural consistency issues to conservative stop/inspect or quarantine labels with rationale and mandatory review.
- Unknown issue codes fail conservative to STOP_AND_INSPECT. Planner performs no mutation, retry, execution, or deletion.
- Added regression tests and documentation; GitHub read-back verification pending, tests not executed locally.


## Cycle 2026-11-30 — reconciliation composition boundary
- Added a read-only facade composing consistency diagnostics and conservative action planning into one structured report.
- Clean snapshots are explicitly reported as no reconciliation required; conflicts recommend stopping for plan review.
- The facade performs no mutation, repair, quarantine, retry, execution, or resume.
- Added regression tests; not run locally. GitHub read-back verification pending.


## Cycle 2026-12-01 — consistency validation hardening
- Hardened snapshot diagnostics against malformed state containers, blank task IDs, malformed dispatch identities, invalid scheduler keys/statuses, and malformed result IDs.
- Added explicit conservative reconciliation classifications for these issue types; unknown issue codes still fail closed.
- Added tests for malformed identity/status and invalid scheduler task keys. Tests not executed locally.


## Cycle 2026-12-01 — result commit consistency inspector
- Added a read-only inspector for the current sequential result receipt/scheduler outcome boundary.
- Detects nonterminal scheduler with receipt, terminal scheduler without receipt, divergence and duplicate/malformed receipts.
- No retry, rollback, mutation or external-work replay; this is diagnostics only and does not provide transactional guarantees.
- Tests and documentation authored; not run locally.


## Cycle 2026-12-01 — unified cycle integrity audit
- Added a read-only facade composing structural consistency and result receipt diagnostics into a single aggregate report.
- Aggregate includes component reports, issue codes/count and deterministic stop/review recommendation.
- No mutation, retry, repair or execution; tests authored and not run locally.


## Cycle 2026-12-01 — CycleKernel integrity audit access
- Exposed unified cycle integrity diagnostics through CycleKernel as a read-only method.
- Added test for clean audit and non-mutation; documentation clarifies the snapshot boundary and limitations.
- Tests authored, not run locally; no runtime execution or transactional guarantee claimed.


## Cycle 2026-12-01 — Recovery replay validation hardening
- Hardened recovery input and event-envelope validation, strict sequence progression, replay allowlist, and checkpoint validation after each replay event.
- Added audit metadata for checkpoint anchor, final replay sequence and replayed event types.
- Replay remains candidate-only; no live mutation, external-work replay or auto-resume. Tests authored, not run locally.


## Cycle 2026-12-01 — result-ingestion compensation boundary
- Result ingestion now attempts optimistic rollback of the cycle receipt if scheduler terminalization fails after receipt recording.
- Failure reports distinguish successful compensation from compensation failure requiring integrity review.
- Best-effort only: no atomic transaction across state/scheduler/journal; concurrency and journal gaps remain. Tests authored, not run locally.


## Cycle 2026-12-01 — journal-aware result ingestion boundary
- Added optional journal intent/commit/abort markers to result ingestion, with prepare failure preventing state/scheduler mutation and post-commit marker failure explicitly requiring reconciliation.
- Journal events contain only compact task/agent/outcome metadata. Protocol is not atomic; crash windows and optional wiring remain.
- Added focused tests and documentation; tests not executed locally.


## Cycle 2026-12-01 — journal result commit sequence inspector
- Added read-only scanner for journaled PREPARED/COMMITTED/ABORTED markers, detecting pending intents, malformed markers, repeated prepare and unmatched/duplicate terminal markers.
- Scanner is diagnostic only and does not repair or resume execution. Tests authored, not run locally.


## Cycle 2026-12-01 — integrated recovery audit
- Added a read-only composition layer combining candidate checkpoint replay, cycle/result integrity, reconciliation planning and journal result-commit sequence inspection.
- Audit failures, pending commit markers, journal sequence anomalies and interrupted execution candidates are surfaced as blockers; clear diagnostics still do not authorize resume.
- Added focused tests and documentation; files reread from GitHub after commits. Tests not executed locally.


## Cycle 2026-12-01 — result receipt and dispatch-status synchronization
- Corrected a consistency gap: accepted result ingestion now updates the cycle dispatch assignment to the terminal status alongside the result receipt, avoiding stale ASSIGNED/RUNNING dispatch status after scheduler terminalization.
- Added identity checks against the matching dispatch assignment; malformed or missing assignment records fail before mutation.
- Compensation restores prior receipt and dispatch lists together (best effort). Updated tests to cover synchronization and compensation. Tests authored, not executed locally.


## Cycle 2026-12-01 — task start dispatch-state synchronization
- Audited task flow registration→reservation→start and found start updated scheduler status to RUNNING but left cycle dispatch metadata ASSIGNED.
- CycleTaskFlow now synchronizes dispatch record statuses and started assignment IDs using optimistic state revision checks, and fails closed on malformed or unmatched state records.
- Added test assertions for synchronized RUNNING status and start receipt. Sequential scheduler/state operations remain non-transactional; partial start may require reconciliation.
- GitHub read-back verification pending; tests authored, not executed locally.


## Cycle 2026-12-01 — explicit completion entry gate
- Added `complete_cycle`: only transitions REFLECTING to COMPLETED when the persisted verification summary is well-formed, explicitly complete, has no unresolved criteria, and contains a non-empty all-met criteria result set.
- Optional CycleKernel integration routes transition through the kernel/journal boundary; optimistic revision checks guard stale snapshots.
- Added tests for passed, unresolved, malformed, wrong-state and revision-conflict cases. Tests not executed locally; the gate trusts the recorded summary and does not independently revalidate evidence.

 
## Cycle 2026-12-01 — completion-summary schema hardening
- Audited the completion gateway against reflection summary shape and found it accepted duplicate/missing criterion identities and malformed evidence-reference containers.
- Added fail-closed checks for unique non-empty criterion IDs, rationale and evidence-reference schema; expanded regression tests.
- Read-back verification performed after GitHub commits; tests authored but not executed. Summary is still trusted and evidence is not independently revalidated here.


## Cycle 2026-12-01 — CycleTaskFlow lifecycle transition through CycleKernel
- Audited task flow and kernel integration; identified the DELEGATING-to-EXECUTING transition bypassing the optional journal-aware kernel.
- Added backwards-compatible optional CycleKernel injection with same-state ownership validation. The flow now routes this transition through the kernel when injected; direct state transition remains for existing callers without a kernel.
- Added regression tests for kernel route and mismatched state owner, and documented the remaining sequential mutation/journal coverage gap.
- GitHub writes made; tests authored, not executed locally. This change does not claim atomic scheduler/state/journal coupling.


## Cycle 2026-12-01 — incremental task-spec state preservation
- Audit found CycleTaskFlow replaced state task_specs on each registration batch although scheduler retained earlier tasks, producing a state/scheduler mismatch.
- TaskFlow now validates prior state record IDs and appends new serialized specs; duplicate IDs across batches are refused before scheduler mutation.
- Added regression tests for incremental registration and duplicate-ID refusal, and documented the remaining sequential scheduler/state mutation boundary.
- GitHub writes; tests authored but not executed locally.

## Cycle 2026-12-01 — transactional cycle runtime and operation journal

- Baseline was not executable: `reconciliation_planner.py` and `test_context_engine.py` contained literal `\n` sequences. Fixed; suite restored to 467 passing before feature work.
- Added `LocalEventStore` operation protocol (`prepare`/`apply`/`commit`/`abort`) with request hashing, terminal-state guards and checkpoints anchored to journal positions.
- Added `CycleRuntime` as the only writer of the protocol; it composes state, scheduler, budget, evidence and validation with explicit ownership and no duplicated state.
- Fixed transition-intent ordering: state transitions first, journal second. A rejected transition leaves no false intent for recovery to treat as fact.
- Added checkpoint validation (identity, anchor, revision, lifecycle, budget, assignments, receipts, evidence, duplicates, gaps) and conservative recovery that classifies PREPARED/APPLIED/COMMITTED/ABORTED and never replays external work.
- Added scheduler bookkeeping reconstruction from declared state and bounded budget refunds for provable compensation.
- Added 18 deterministic tests, including crash-after-snapshot recovery, persistence failure, journal divergence, checkpoint corruption and duplicate detection.
- Verification: `python -m pytest tests -q` -> 485 passed in 20.93 s; `tests/test_cycle_runtime.py` -> 16 passed.
- Runtime commit `57fb60e`; baseline commit `2ca9470`; branch `aca2-runtime` tracking `origin/brain-v2`.
- Open: no distributed atomicity claim; in-memory evidence between checkpoints; no operator reconciliation command; no real process-crash or multi-process concurrency test.

## Cycle 2026-12-01 — adversarial reliability lab, invariants and recovery stress

- Added a read-only cross-owner invariant auditor (`brain/runtime_invariants.py`) covering identity, dispatch/start/ingest alignment, receipts, lifecycle, budget, evidence and durability.
- Added deterministic model-based sequences (20 seeds, illegal probes, shrink-to-minimal failing prefix), adversarial sequences A-H, boundary fault injection, a recovery stress matrix, and one long two-task integration scenario with a compensated ingestion failure and a commit crash.
- Confirmed six defects on `198f1bd` with standalone repros: expired evidence completing, VERIFYING with an active task, completion trusting a stale summary, orphan `result_commit_prepared`, tampered dispatch identity accepted at start, and scheduler restore accepting unmet dependencies.
- Fixed all six plus: dispatch/register compensation no longer swallows failures, journal writers take a write lock before reading the chain tail, unknown operation states are incomplete, completion requires an evidence store, and the runtime shares one budget with the scheduler.
- Added result-envelope abort on receipt-write failure, verification through the execution barrier, live evidence/scheduler revalidation at completion, and dependency validation in scheduler restore and checkpoint recovery.
- Verification: `python -m pytest tests -q` -> 565 passed in 26.87 s (baseline 485); 80 new tests collected. Real subprocess rollback and two-connection journal tests included; all other faults are simulated in-process.
- Code commit `c885d5d0972721217fccda789c4b80e84e0f6ae4`; baseline `198f1bd`; branch `aca2-runtime` tracking `origin/brain-v2`.
- Open, most critical: a dependent task cannot be dispatched after the first start moves the cycle to EXECUTING (O1). Also open: no distributed atomicity, in-memory evidence between checkpoints, no reconciliation command, recovery trusts the checksummed runtime checkpoint without full replay cross-check, and no multi-process runtime-operation test.

## Cycle 2026-12-01 - multi-wave DAG execution and journal/checkpoint reconciliation

- Closed O1: dispatch is legal in DELEGATING (wave 1) or EXECUTING (later waves). Added the read-only planner `brain/cycle_waves.py` (ready set, in-flight barrier, deterministic order, DAG layer labels) and runtime batch helpers `next_wave` / `dispatch_wave` / `start_wave` / `cancel_task`.
- Contracted dependency semantics: duplicate dependency entries now raise in TaskSpec; cycles and missing IDs are rejected before mutation; failure/blocking/cancellation propagates transitively with an order-independent fixpoint; the planner never removes or satisfies a dependency to make work runnable.
- Fixed four defects found while implementing: single-pass, insertion-order-dependent blocked cascade; scheduler restore rejecting legitimate states whose transitively blocked dependents have no dispatch record; dispatch compensation cancelling the reservation (making retry impossible) instead of releasing it; commit-marker failures escaping as raw exceptions instead of RuntimeTransactionError.
- Added `brain/runtime_reconciliation.py` and `CycleRuntime.reconcile()`: read-only comparison of checkpoint revision, live state, snapshot schema, budget, evidence, lifecycle, scheduler assignments, journal order/tail and operation payloads. Operations are classified IGNORE / FINALIZE / MANUAL_REVIEW; only durably snapshotted APPLIED markers may be finalized. Recovery merges reconciliation issues and keeps an operation APPLIED when its own finalization write fails.
- Fault injection at wave discovery, reservation, start, ingestion, scheduler completion, checkpoint persistence, commit marker, recovery verify/operations and next-wave planning. All faults are simulated in-process exceptions; no real crash, SIGKILL or disk-full case exists.
- Extended rather than replaced the model-based suite: 20 seeded multi-wave sequences over A+B -> C(dep A)+D(dep B) -> E(dep C,D), auditing invariants and reconciliation after every action, with optional illegal probes and deterministic failure/cancellation branches and shrink-to-minimal-prefix retention. Updated the two tests that encoded the old DELEGATING-only rule; none deleted or weakened.
- Tests: 68 new (11 multi-wave, 4 three-wave integration, 14 reconciliation, 14 wave-fault, 20 seeded model sequences, 5 contract tests across dispatch/task flow). Focused run: 131 passed in 13.89 s. Full suite: 633 passed in 35.64 s (previous 565).
- Code+tests commit `f3f0238`; baseline `e5645de`; docs commit follows; branch `aca2-runtime` tracking `origin/brain-v2`. Push attempted after the docs commit; the read-back result is reported in the session record, not claimed here.
- Labels: three-wave execution, dependency refusal, ordering, budget and recovery-no-rerun are proven by tests with injected deterministic workers; boundary faults are simulated; a real process crash and multi-process concurrency remain not tested.
- Open: O2/O3/O5/O6/O7/O8 unchanged; O4 only partially addressed (read-only report, no mutating operator command). complete_cycle does not treat CANCELLED as unresolved (operator intent), now pinned by a test; criteria must not reference cancelled tasks.


## Cycle 2026-12-02 - durability, recovery and transactional consistency (Mission 4)

- Audited `e4331ef` independently and reproduced four defects against that commit in a detached worktree: two connections could both overwrite a checkpoint with no conflict and lose an acknowledged revision; evidence had no durable rows and disappeared after a process loss; orphan journal markers were invisible to recovery; and a hand-written COMMITTED operation row was trusted. Inspection also showed the checkpoint anchor, runtime checkpoint and evidence were written in separate transactions.
- `LocalEventStore` now has a per-cycle checkpoint `generation` with compare-and-swap (`expected_generation` / `expect_absent`, `CheckpointConflict`), durable checksummed `evidence_records`, `save_evidence` / `load_evidence`, and a single `BEGIN IMMEDIATE` transaction that writes evidence markers, evidence rows, the legacy anchor and the runtime checkpoint. Stored payloads are decoded with a duplicate-key-rejecting JSON hook; WAL commits use `synchronous=FULL`.
- Evidence status is now governed by an explicit transition table (`EXPIRED` terminal, `CONTRADICTED` cannot become `SUPPORTED`); same-identity rewrites are journaled with old and new checksums instead of silently replacing history.
- Added `verify_operation_journal()`: it cross-checks every operation row against prepare/apply/commit/abort markers and reports orphan, missing, duplicate, contradictory and row-behind states plus malformed result-commit envelopes. Recovery merges the checkpoint evidence view with durable rows and classifies unavailable / contradicted / expired / unsupported / not-durable findings.
- Rewrote `CycleRuntime.recover()` as an ordered protocol (inspect, verify integrity, validate checkpoint, classify operations, validate evidence, validate budget, reconstruct owners, verify invariants, decide) with verdicts and `CLEAN` / `BOOKKEEPING_FINALIZED` / `MANUAL_REVIEW` / `RECOVERY_REFUSED` classifications. APPLIED operations are finalized only when every validation is clean; a runtime that never read an existing durable checkpoint must recover before writing, and the first write uses `expect_absent`.
- Tests: 37 new (`tests/test_runtime_durability.py`, `tests/test_runtime_multiprocess.py`, two subprocess children). They cover CAS across connections and real processes, atomic bundle rollback, durable evidence and provenance, status-transition refusal, journal corruption, protocol ordering, seeded independent models, eight abrupt-death boundaries and a real OS kill mid-transaction, with a call log proving recovery repeated no external work. Full suite: 670 passed in 41.62 s (baseline 633); `hypothesis` is not installed.
- Commits `94e5bc8`, `bcd6cfb`, `d9bc433`, `4708008`; docs commit follows. Branch `aca2-runtime` tracking `origin/brain-v2`; push/read-back result is reported in the session record, not claimed here.
- Labels: process death is real (`os._exit`/`kill`), not a simulated exception; power loss, multi-host atomicity, disk-full and O4/O7 remain unproven or open. Full analysis and interview traceability: `docs/ACA2_DURABILITY_RECOVERY_MISSION_2026-12-02.md`.


## Cycle 2026-12-02 — Mission 5 operator reconciliation design

- Reviewed repository rules, Mission 4 report, pre-repository design history and the actual development-cycle ledger on `brain-v2`.
- Authored and committed `docs/ACA2_MISSION_5_OPERATOR_RECONCILIATION_DESIGN_2026-12-02.md` as a design baseline, not an implementation claim.
- Defined a conservative operator workflow: read-only inspection and preview; typed resolution proposals; generation/journal-head/issue-fingerprint/policy-version preconditions; explicit confirmation; append-only decision events; idempotency; transactional writes; stale-proposal refusal.
- Explicitly prohibited external-work replay, arbitrary state setters, unsafe integrity overrides, and converting acknowledged uncertainty into a claim of external success.
- Defined the source-audit-first migration plan to converge `CycleRuntime.recover()` and legacy `RecoveryManager` on one authoritative validator while preserving versioned historical data.
- Added policy/test requirements for finding-to-resolution mappings, concurrency, crash interruption, transaction rollback, legacy compatibility, and end-to-end uncertainty handling.
- Interview traceability uses the retained reconstructed summary only; no missing interview answers are invented or presented as verbatim.
- GitHub commit: `4b3d62425bce680267a1a27bb6f4189a28f8dae5`; file and branch head were read back successfully.
- Status: documentation/design only. No runtime source code changed and no tests were run for this design document. Mission 5 implementation must begin with source inventory and policy mapping.


## Cycle 2026-12-02 — master roadmap and module sequencing

- Read repository `AGENTS.md`, `README.md`, Mission 4 durability report, Mission 5 design and the complete cycle ledger from `brain-v2`.
- Inspected current source for `brain/cognition.py`, `brain/autonomy.py`, `brain/consolidation.py`, `brain/skill_synthesis.py`, `brain/task_planner.py` and `alontito/model.py`.
- Confirmed important repository constraints: `main` deploys GitHub Pages; runtime is local-only; `own/teacher/offline` model roles are separated; generated skill code remains inert because AST validation is not a sandbox; no game layer may be reintroduced.
- Recorded bounded source observations without extrapolating to unseen modules: cognition scaffold and heuristic decomposition exist; own-model gateway exists; autonomy/consolidation exist and need deeper integration audit; task planner is heuristic and distinct from typed DAG scheduling; skill synthesis currently refuses unsafe execution.
- Created `docs/ACA2_MASTER_DEVELOPMENT_ROADMAP_2026-12-02.md` with the cycle protocol, target module map, dependency order C00–C21, current observations, definition of done and status vocabulary.
- Next active cycle: C00 complete repository/source/caller/test/schema inventory, followed by C05 Mission 5 recovery-entry-point and finding-to-resolution policy audit. No mutating operator reconciliation is authorized before the audit.
- GitHub commit: `502d1deac4af1fc6d556697a636faf50eea2a308`. This cycle is architecture/documentation plus a limited source read; no runtime source was changed and no tests were executed in this session.


## Cycle 2026-12-02 — C00 source audit working report and specialist delegation

- Re-read repository `AGENTS.md` and `MODEL.md`; inspected the exact `brain-v2` source tree at the pre-audit documentation head.
- Inspected the core ACA2 contracts, state/lifecycle owners, runtime, recovery/reconciliation modules, SQLite store, scheduler/dispatch path, evidence validation, context selection, learning/autonomy modules, and selected live application entrypoints.
- Confirmed multiple distinct recovery/reconciliation implementations: `CycleRuntime.recover()`, legacy `RecoveryManager.recover()`, `recovery_audit.audit_recovery_path()`, plus read-only reconciliation helpers. The Mission 5 split-authority concern is supported by source.
- Identified overlapping scheduler implementations (`TaskScheduler` and `AgentScheduler`) and an apparent contract gap: `AgentDescriptor.max_concurrent_tasks` is validated but the inspected dispatch path does not enforce it.
- Confirmed that the inspected ACA2 source tree does not yet contain a dedicated Knowledge Graph or Active Topic Memory implementation. `ContextEngine` is currently a simple deterministic selector with approximate token estimation, not a fully integrated context pipeline.
- Recorded the implementation-status matrix, recovery authority map, selected test inventory, follow-up risks and explicit audit limitations in `docs/ACA2_C00_SOURCE_AUDIT_WORKING_REPORT_2026-12-02.md`.
- Added `docs/ACA2_AGENT_DELEGATION_PROTOCOL_2026-12-02.md`: Manus for concrete rigged 3D assets, Genspark for defined photographic assets, Gemini for inline-supplied multimodal/long-form review, Grok for bounded adversarial review, and DeepSeek only for self-contained tasks that do not depend on external links. These are user-reported tool capabilities, not independently benchmarked guarantees.
- No runtime source files changed and no tests were executed in this session. GitHub commit status returned no checks for the audited base commit; Mission 4's 670-test result remains historical agent-reported evidence.
- C00 status: PARTIAL. Exhaustive import/caller tracing, application composition, SQLite schema/migration comparison and full recovery call-site inventory remain open. No Mission 5 mutating API is authorized before those audits.
- Documentation commits: delegation protocol `178b1f6cc01022557c6cac2dbefa43cf90ee9408`; C00 report and correction `de00cbfa8a723fbb83a6d4824ed722bbfee73f2d`, `4e4e3f612d767da487d2d4a5ae12cc90e694ec69`.


## C00 continuation — live application composition and persistence map

- Extended the C00 report after inspecting `alontito.py`, `alontito/app.py`, `alontito/agent.py`, `alontito/brain.py`, `alontito/memory.py`, `brain/experience_memory.py`, `brain/learning_engine.py` and `alontito/model.py`.
- Confirmed the live startup path: `alontito.py` → `alontito.app.main` → `App` constructs legacy `Memory`, `Brain`, `Agent` and MCP server. The live `Agent.answer()` uses `brain.cognition.CognitiveCore` → `ModelGateway`, and recall uses legacy Memory plus ExperienceMemory. No ACA2 `CycleRuntime`, `CognitiveStateManager`, `AgentScheduler` or `ContextEngine` is constructed in the inspected app initialization path.
- Mapped separate persistence stores: JSON memory, JSONL journal, ExperienceMemory SQLite, LearningEngine SQLite + curated JSONL, and caller-supplied ACA2 event-store SQLite. Schema setup is distributed across constructors; no common schema-version/migration registry was identified in the inspected stores.
- Updated `docs/ACA2_C00_SOURCE_AUDIT_WORKING_REPORT_2026-12-02.md` with the live application composition and persistence boundary map.
- Status remains PARTIAL: full import/caller tracing and all legacy schema/data migration paths still need inspection. No runtime source was changed and no tests were run.
- Commit: `7e2d6b61682d5e241f44748123ed18ba9f81b05a`.


## C00 continuation — scheduler, recovery callers, storage schemas and CI inventory

- Re-inspected the recursive repository tree and the relevant production/test modules.
- Confirmed the live application startup and answer path do not construct ACA2 `CycleRuntime` or either recovery service. The default `RecoveryManager` caller found in production source is `brain.recovery_audit.audit_recovery_path()`; tests directly cover both that path and `CycleRuntime.recover()`.
- Compared `TaskScheduler` and `AgentScheduler`: they are distinct APIs with overlapping DAG/slot/budget capabilities. The newer `AgentScheduler` is used by `CycleRuntime` and `dispatch_planner`; the older `TaskScheduler` is independently tested and has no inspected compatibility/deprecation adapter.
- Strengthened the per-agent concurrency finding: `AgentDescriptor.max_concurrent_tasks` is validated but the dispatch planner selects the first sorted candidate and the scheduler only enforces a global parallel-slot count. The current dispatch tests do not test per-agent concurrency.
- Mapped schemas for legacy JSON memory, ACA2 event/checkpoint/operation/evidence tables, ExperienceMemory SQLite and LearningEngine SQLite. Schema evolution is distributed across store constructors; no common schema migration registry or legacy-to-ACA2 data migration path was identified in the inspected code.
- The recursive branch tree did not expose a `.github/workflows/` directory, and the audited commit has no GitHub status checks. A reproducible test baseline remains unavailable; no tests were run in this pass.
- Expanded `docs/ACA2_C00_SOURCE_AUDIT_WORKING_REPORT_2026-12-02.md` with exact caller evidence, scheduler comparison, per-agent concurrency gap, storage schema map, and CI limitations.
- C00 remains PARTIAL. Complete all-Python import graph, remaining persistence/migration review and executable test baseline before closure.
- Commit: `cbcb6dcefc228f7eebc271b582ea21fd5c876b06`.


## C00 continuation — documentation/source drift correction

- Compared `MODEL.md` claims against the actual `brain/skill_synthesis.py` implementation.
- Found and corrected two stale claims: the removed `roblox_watch_back` animation was still listed, and the skill-synthesis section described an active smoke-test/registration pipeline even though the implementation intentionally refuses all generated-code execution and registration.
- Removed the stale game-animation entry, renumbered the remaining listed clips, rewrote the skill-synthesis section to document the current fail-closed behavior, and corrected the misleading `synthesize()` method docstring.
- No runtime behavior changed; no generated code is executed or registered.
- Updated the C00 audit report with this evidence.
- Commits: `85e17a9d4882be4c43f26e36e8336ad3fecde517` (`MODEL.md`), `9e449274723aaf3f07228c3c01b40cd5c82b0363` (`brain/skill_synthesis.py` docstring), `c3d5e15c5b87e7927b797e953977bb38bb3296c3` (audit report).


- Follow-up verification found one more stale sentence in the `MODEL.md` conclusion that still claimed active skill synthesis. Corrected it to state that executable skill synthesis remains disabled until verified isolation exists.
- Follow-up documentation commit: `6ab311e47b5f81dc08effd81fdf49e1a80cb29eb`.


## C00 continuation — terminal and Pult entrypoint tracing

- Inspected `alontito.py`, `alontito_launcher.py`, `pult/server.py`, `alontito/mcp_server.py`, `alontito/agent.py`, and the legacy `alontito/brain.py`.
- Confirmed two production entry surfaces: terminal `alontito.py → alontito.app.main → App`; and desktop/web `alontito_launcher.py → pult/server.py → AgentBinding → alontito.agent.Agent`.
- Confirmed both use the legacy request path: `Agent.answer()` routes built-in skills or `brain.cognition.CognitiveCore`, which uses the own-model gateway; offline response is explicit when the own model is unavailable. Own-model conversations are recorded as unapproved learning examples and experience records.
- Clarified that `alontito.brain.Brain` is a legacy reflection/summary helper, not the ACA2 cognitive kernel; its `propose()` deliberately returns `None`. Pult background autonomy also calls the legacy `Agent.autonomy_tick()`.
- Updated C00 report with the two production paths and migration implications. No runtime behavior changed.
- Commit: `f5e6905c3d2c3d23071a81984bbd8baa7b0d3bd9`.


- Updated the master roadmap with the confirmed terminal/Pult entrypoint map and explicit adapter-based migration requirement.
- Roadmap commit: `170e18074d2f5e570ada6997636cf9ee177435e1`.


## C00 continuation — first-pass import graph and persistence reliability review

- Counted the recursive Python tree at branch head 3391b41ef8fbd54214b85efe05be403ba108e052: 157 Python files total (84 non-test source files; 73 test/support files).
- Completed first-pass static import extraction for all 84 non-test Python files, including root entrypoints, legacy application, ACA2 modules, Pult, evaluation, training and tools. Conditional imports, dynamic loaders and attribute-level callers remain open; this is not runtime proof.
- Confirmed cross-layer edges brain.autonomy → alontito.selfdev and brain.consolidation → alontito.memory, alongside legacy alontito.agent → brain cognition/autonomy/learning/experience. The brain package is not yet a cleanly isolated integration boundary.
- Added source-level persistence risks to the C00 report: legacy Memory.VERSION is not enforced by load(); ExperienceMemory/LearningEngine default paths are CWD-relative; approved JSONL export and SQLite exported-state commit have a crash window that can duplicate output on retry. None of these risks was reproduced in a runtime test.
- Updated C00 report and master roadmap. No runtime source changed; no tests executed. C00 remains PARTIAL; C05 policy audit and Mission 5 mutating reconciliation remain blocked pending C00 closure.
- C00 report commit: 01afb6e498eab33d414bcad1c37d1e4d5f9d4ebd.
- Roadmap commit: 02f255aab6e6247057d35579ee9445c1d9a25da8.


## C00 continuation — dynamic loader and runtime caller verification

- Completed cross-file symbol-reference scan over all 84 non-test Python files for CycleRuntime, CognitiveStateManager, AgentScheduler, ContextEngine, RecoveryManager, OpusLocalCore, NeuroLab and VoiceInterface.
- No production caller/constructor for CycleRuntime, OpusLocalCore, NeuroLab or VoiceInterface was found outside their own source modules. ACA2 runtime remains internally composed/tested but not wired into Agent/App/Pult.
- Inspected dynamic loaders: SkillSynthesizer and OpusLocalCore refuse generated-code creation/loading/registration; omni_link only checks package presence; desktop_pet launches its own explicit child script. Keep generated Python inert.
- Confirmed CycleCheckpoint rejects unsupported revisions (revision 1 only); event payloads remain open dictionaries and no journal event-schema migration registry was found.
- Corrected persistence path risk: standard .bat launchers and Pult set cwd to repository root, so relative paths are stable in supported launch paths; arbitrary direct invocation from elsewhere remains a latent risk.
- Updated C00 report and roadmap. No runtime source changed; no tests executed. C00 remains PARTIAL.
- C00 report commit: 6cc413781cfa27d10eeed5d80a0bd9c64080dce4.
- Roadmap commit: f7c87f5f815e58620c2cfc82e3699a32cb376d42.


## C00 continuation — checkpoint serialization and test-tooling contract

- Verified strict checkpoint revision handling: CONTRACT_VERSION=1 is enforced by CycleCheckpoint construction/from_dict and used by both recovery paths. EvidenceRecord validation, durable evidence checksums and journaled status transitions are present.
- Identified the remaining compatibility boundary: nested checkpoint state, runtime extras, evidence metadata and general event payloads remain dictionaries without a separate event-schema version/migration registry.
- Identified a test reproducibility gap: requirements.txt and requirements-training.txt do not declare pytest, and no requirements-dev.txt or pyproject.toml/test dependency manifest exists, although the prescribed suite command uses pytest and tests import it.
- Updated C00 report and roadmap. No runtime source changed; no tests executed. C00 remains PARTIAL pending reproducible test tooling and final recovery/data-compatibility review.
- C00 report commit: 1fe79473f8c31d60d200b822b9a4a6d4a1dc8871.
- Roadmap commit: d9633b12717678b9ff3733425baecb75035c3c80.


## C00 continuation — failed result-compensation marker gap

- Traced result ingestion: `result_commit_aborted` includes `compensation_succeeded=False` when rollback of the cycle receipt fails after scheduler.finish() fails. The outer CycleRuntime operation preserves `needs_reconciliation` and remains APPLIED.
- Legacy RecoveryManager currently removes all result_commit_aborted events from open_operations without checking the compensation flag. journal_integrity and journal_commit_inspector validate envelope ordering but not compensation outcome. recovery_audit defaults to this legacy RecoveryManager; separate state/scheduler audits may still catch divergence, but the explicit failed rollback signal is discarded by the candidate path.
- No failure-injection test was found for failed compensation or missing/malformed flag values. Required C05 behavior: only strict true confirms compensation; false/missing/malformed remains unresolved and blocks clean classification.
- Finding added to C00 report and roadmap. No runtime source changed; no tests run. C00 remains PARTIAL; carry this into C05 recovery policy before implementation.
- C00 report commit: 9b89b1aacd72680ddef6a66002f5fcdb4d8bc1be.
- Roadmap commit: 81c10c1fc7e0f7730392f9e4fa25c1bbbe553e05.


## C00 correction — existing compensation failure fixture

- Full recovery-test inventory found `tests/test_result_ingestion_compensation.py::test_compensation_failure_is_explicit`; it already injects scheduler.finish() and receipt rollback failure and verifies the explicit review-required outcome. Earlier wording that no such ingestion-boundary test existed was corrected in the C00 report.
- Missing coverage is downstream: RecoveryManager, journal_commit_inspector and recovery_audit are not tested with false/missing/malformed compensation outcome flags. The composed recovery_audit also checks state/scheduler consistency and should detect the existing fixture's receipt/RUNNING mismatch; do not claim the entire audit would be clean. The narrower defect is that the recovery candidate and journal-sequence inspector discard the explicit compensation result.
- C00 report correction commit: 9f490c52a723befc9821fd26d2de918bd2a037bb.
- Roadmap correction commit: 8192eb525cb3e109f588527efc9546670f1b57ba.


## C00 continuation — test discovery defect

- Found two methods in `tests/test_local_event_store.py` (`test_event_cursor_global_and_cycle_scoped`, `test_event_cursor_validation`) defined inside the module-level `if __name__ == "__main__":` suite after `unittest.main()`. They are not defined during pytest module import and therefore are not collected; direct execution invokes unittest.main() before reaching them.
- Confirmed by source structure only; no tests or test code changed and no collection command was run. Require a targeted pytest collection check after moving them to class/top-level scope.
- C00 report commit: 99d87bbb551f38e0e3386ce2a99c2b35845e8d21.
- Roadmap commit: 4f38afa90af90862b2a5afd4a42cd5fead7699e8.


## C00 continuation — complete static test-discovery scan

- Scanned all 73 Python files under `tests/` for test methods defined within module-level `if __name__ == "__main__":` suites. Only the two already identified in `tests/test_local_event_store.py` were found; no other matches in this specific static pattern scan.
- C00 report update: 8385d0340cb66f4f0217ed9a6bd385fe6ddf45f9.
- Roadmap update: ab67eeebfc3bd22423db34c6f04b2ce77c5ea661.


## C00 continuation — recovery protocol cardinality mismatch

- Recovery protocol documentation says each step name is emitted exactly once. `CycleRuntime.recover()` currently emits `decide/FINALIZED` inside the per-operation finalization loop, so multiple safe APPLIED candidates produce duplicate `decide` entries; ordering does not deduplicate them.
- Existing tests cover clean protocol cardinality and a single finalized operation only. Required regression: multiple finalization candidates; assert exactly one of each `recovery_protocol.STEPS` name and aggregate final verdict.
- C00 report commit: bccd51cee42b8c6453cfccf5502c5021bce6bf42.
- Roadmap commit: 0072930b3896dada1336870340c9d83c76937282.


## C00 continuation — malformed checkpoint contract findings

- `CycleCheckpoint` schema revision currently accepts boolean `True` because it compares equal to integer revision 1. Require a strict non-bool integer and add negative contract/recovery tests.
- `_validate_snapshot()` can perform set membership on malformed unhashable dispatch task_id/status values before validating types. `CycleRuntime.recover()` does not catch exceptions from this validator, so malformed serialized state can escape as TypeError rather than a typed fail-closed report. Add type guards and adversarial tests.
- C00 report commit: f4a5d254c3ca5beb329bbad7a9c9fda9d83cab7a.
- Roadmap commit: 58921d3540ee514b56067c1895e8393c1512dac9.


## C00 continuation — result-commit abort transition disagreement

- Re-read the result ingestion and both journal inspectors. `result_commit_aborted` includes a strict boolean compensation result, but legacy `RecoveryManager` and both journal inspectors ignore it. False/missing/malformed must remain unresolved; only literal `True` permits a compensated abort to close cleanly.
- Found inspector disagreement on retry: `journal_integrity._envelope_issues()` permits prepare → abort → prepare, while `journal_commit_inspector` rejects prepare after any terminal marker. The ingestion boundary permits retry after successful compensation because the receipt has been rolled back and the task remains active.
- Existing ingestion tests already cover compensation success and failure. Missing coverage is downstream: inspector parity, recovery candidate classification and composed audit behavior.
- Required C05 prerequisite: one shared result-commit transition validator and cross-layer tests. No runtime code/tests changed; no test suite executed.


## C00 continuation — malformed result status accepted as FAILED

- Inspected `CycleRuntime._validate_snapshot()` and `brain/result_commit_inspector.py`. Both coerce receipt status using `str(value).casefold()`; missing, non-string or unknown values are treated as failure. A malformed receipt paired with scheduler `FAILED` can therefore evade these specific integrity checks.
- Require a non-empty string from the explicit result-status vocabulary before deriving terminal outcome; malformed/unknown values must block clean recovery. Add adversarial persisted-snapshot tests for missing, null, list/dict and unknown status.
- This is a source-level validation gap, not an observed production incident. No runtime code/tests changed; no test suite executed.


## C00 continuation — operation request identity not bound to journal marker

- `verify_operation_journal()` does not recompute the operation row's request hash from its stored kind/request, or compare the prepare marker's kind/hash with the row. It also does not verify subsequent marker kind fields against the operation row.
- Because the operation table is separate from the event hash chain, table-only changes to request/kind/hash may evade this verifier while state and sequence columns remain aligned. This is a source-level finding, not an executed tampering reproduction.
- Add strict request/result shape checks, hash recomputation, marker payload parity checks and table-only mutation tests. No runtime source/tests changed; test suite not run.


## C00 continuation — legacy checkpoint payload lacks an integrity checksum

- `load_checkpoint()` checks the journal hash chain and the anchor event hash, but not a checksum over the independent `checkpoints.payload` value. The event hash does not bind that payload.
- A valid-schema payload-only database edit can reach legacy `RecoveryManager` without an integrity error. The newer runtime checkpoint has a checksum; the legacy checkpoint row does not.
- Add a versioned payload+cycle+anchor checksum with migration, or retire the legacy replay path as part of recovery unification. Add valid-schema payload-only tampering coverage. No runtime changes/tests changed; test suite not run.


## C00 continuation — durable evidence rows not bound to evidence journal

- `load_evidence()` validates the row's own payload checksum but does not reconcile `recorded_seq` and final checksum/status against `evidence_recorded` and ordered `evidence_updated` markers. Legacy replay does not perform that cross-check either.
- A table-only edit to both evidence payload and row checksum can evade the local check while the journal retains the original checksum history. This is a source-level finding, not an executed tampering reproduction.
- Add a read-only evidence journal verifier and adversarial row/marker tests. No runtime source/tests changed; test suite not run.


## C00 continuation — operator-facing audit omits operation-table verifier

- `CycleRuntime.recover()` invokes `verify_operation_journal()`; `recovery_audit.audit_recovery_path()` does not. It uses legacy replay, result-commit envelope inspection and cycle integrity, but never checks `LocalEventStore.operations()` against operation markers.
- The current audit tests use fake store/manager objects and cannot prove operation-row/journal parity is checked. The unified audit must compose the single authoritative verifier and block on unavailable or inconsistent results.
- No runtime source/tests changed; test suite not run.


## C00 continuation — atomic writes confirmed; recovery readers remain split

- CycleRuntime._persist_snapshot() uses save_runtime_checkpoint() with the default legacy write enabled. The store writes evidence markers/rows, legacy checkpoint, and runtime checkpoint in one SQLite transaction. Operation markers/rows and evidence markers/rows are similarly paired transactionally; synchronous=FULL is configured, but hardware/power-loss safety is not proven.
- The readers still diverge: CycleRuntime.recover() loads the checksummed runtime checkpoint; legacy RecoveryManager.recover() loads the legacy checkpoint. They do not compare both records when both exist. Normal writes are atomic, so this is not a routine partial-write claim; it is a dual-authority/migration/manual-corruption parity gap. C05 must retire the legacy reader or add a temporary parity check.

## C00 confirmation — external work is not replayed by legacy recovery

- RecoveryManager replays only the explicit local-state allowlist. Operation and evidence markers are metadata; unknown events fail closed with ReplayError.
- Existing tests cover rejection of execute_external and reconciliation for an EXECUTING checkpoint. Source-level confirmation only; no tests run by ChatGPT.


### 2026-12-03 — C00 recovery/persistence source pass

Inspected the current `brain-v2` implementations of `RecoveryManager`, `CycleRuntime.recover()`, `LocalEventStore`, `verify_operation_journal()`, both result-commit inspectors, `RecoveryAudit`, evidence persistence/retrieval, and the corresponding test fixtures.

New report sections 3N–3R document: compensation/abort policy disagreement; operation request identity not bound to journal markers; RecoveryAudit omission of operation/evidence verifiers; evidence row/journal history not cross-validated; duplicate terminal protocol decision steps for multiple finalization candidates. Positive findings include atomic transaction pairing on writes and no external work replay in the inspected recovery readers.

C00 remains PARTIAL. No runtime source or test code changed; no tests run by ChatGPT.


### 2026-12-03 — static caller inventory completed

Scanned all 157 Python files on `brain-v2` (84 production/source files, 73 test files) for recovery/checkpoint/evidence entry-point symbols. Production references are limited to CycleRuntime, RecoveryManager, RecoveryAudit, LocalEventStore, journal integrity and runtime reconciliation modules; no other production Python file matched the audited symbol set. Terminal/Pult live entrypoints were included and do not instantiate either recovery service.

The recovery source packet was added for external review. C00 remains PARTIAL / TEST BASELINE BLOCKED because no reproducible test suite run was performed by ChatGPT. No runtime/test source changed.


### 2026-12-03 — test baseline setup

Added `requirements-dev.txt` and a GitHub Actions workflow restricted to pushes/PRs targeting `brain-v2`. README now uses the canonical pytest command and no longer describes disabled skill synthesis as active. Fixed collection of two event-cursor tests in `tests/test_local_event_store.py` by moving them before the script guard. Runtime behavior unchanged.

Workflow run 3 is pending at `5d4c68ab6e40c1c60f0a437ac1f1297fcb115f09`; no test result claimed yet.


### 2026-12-03 — C00 closed

C00 audit baseline completed: static scan of 157 Python files (84 source + 73 tests), recovery/persistence source review, and successful full CI test run. GitHub Actions run 3: `python -m pytest tests/ -x -q` → **672 passed in 13.65s** (Python 3.12.16).

Known recovery/persistence findings remain open for C05; C00 closure means the baseline and source inventory are established, not that those defects are fixed. Runtime code unchanged; one test collection fix committed.


### 2026-12-03 — C05 source/policy audit and contract drafted

With C00 closed (672 pytest tests passing in CI), performed C05 source/policy audit and added:
- `docs/ACA2_C05_SOURCE_POLICY_AUDIT_2026-12-03.md`
- `docs/ACA2_C05_RECOVERY_INTEGRITY_CONTRACT_2026-12-03.md`

The contract separates read-only inspection from preview/confirm mutation, defines operation/result-commit/evidence state machines, binds row/journal/checkpoint identities, prohibits external replay and inference of external truth, and supplies a 24-case adversarial acceptance matrix.

Design only; no C05 runtime code changed. Next: independent review of branch-specific sources and contract, reconcile, then freeze policy before implementation.


### 2026-12-03 — C05 external review packet

Created `docs/ACA2_C05_EXTERNAL_REVIEW_PACKET_2026-12-03.md` with exact public branch/revision, source links, tests, current audit/contract, and verified CI evidence. The packet explains that `main` is the default branch while ACA 2.0 is on `brain-v2`, which explains the previous no-source review.

No C05 runtime code changed. Next: independent review, reconcile findings, freeze policy and test matrix before implementation.


### 2026-12-03 — C05 result-ingestion compensation deepening

Additional source review of scheduler finish ordering and the CycleRuntime wrapper found a gap between receipt rollback and aggregate owner compensation. Added C05-SRC-15–18 and updated the contract: scheduler snapshot must be verified/restored after a failed finish; compensation flag must cover every local owner; result-commit envelopes must bind to outer op_id/request/result digest; outer COMMITTED semantics must distinguish a durable rejected command from task success.

Contract acceptance matrix was expanded to 30 cases, then extended to 40 after Grok's independent ACCEPT WITH CONDITIONS review. Design only; no C05 runtime code changed.


### 2026-12-03 — C05 autonomy/retry policy refined

Updated the contract to distinguish read-only inspection from a separate internal deterministic bookkeeping-finalization gate. Routine clean cases do not prompt the owner; critical or ambiguous findings do. Compensated result retry requires a new op_id and the same verified durable result digest; the old committed op_id returns cached outcome and no worker is replayed.


### 2026-12-03 — C05 adversarial test plan

Created `docs/ACA2_C05_TEST_IMPLEMENTATION_PLAN_2026-12-03.md`, mapping contract cases T01–T40 to proposed pytest modules, real SQLite fixtures, crash/multiprocess checks, existing tests to extend and implementation order. Design only; no C05 tests implemented. DeepSeek's future task is to adversarially review this plan after external source/contract review.


### 2026-12-03 — second full-suite confirmation

A second GitHub Actions run completed successfully after the C05 audit/contract updates: run 38, commit `89f6827850257126df70198dc23653c424427c68`, `python -m pytest tests/ -x -q`, **672 passed in 8.09s**. Runtime/test files were unchanged between run 3 and run 38; this confirms the current implementation baseline remains green.


### 2026-12-03 — Grok C05 review reconciled; contract not frozen

Grok reviewed `brain-v2` at its reported target and returned ACCEPT WITH CONDITIONS. The reviewer did not run pytest; 672 passed remains GitHub Actions evidence, not a local run by the reviewer. Reconciliation report: `docs/ACA2_C05_GROK_REVIEW_RECONCILIATION_2026-12-03.md`.

Contract corrections recorded:
- standalone/historical boolean compensation flags are untrusted; only a versioned per-owner proof bound to outer op_id/request/result identity can establish COMPENSATED_ABORT;
- complete outer × inner protocol matrix now includes missing inner abort marker and the explicitly legal rejected-command pair;
- T08 classification corrected; T17 now includes partial failure on the second finalize;
- confirmation requires server-derived write set, expiry validation, cycle-scoped idempotency and transactional post-state classification;
- operator acknowledgement/ATTACH_EVIDENCE cannot independently set external_outcome_status=KNOWN;
- matrix extended to T31–T40 for the review's additional edge cases.

C05 remains design-only, contract not frozen, no runtime or C05 test code changed. Next: consistency/readback audit of the corrected docs and branch-specific review packet refresh. `main` untouched.


### 2026-12-03 — C05 follow-up source verification

A focused read of the current branch source confirmed three additional audit gaps and recorded them as C05-SRC-20–22:
- `CycleRuntime.ingest_result()` derives outer commit eligibility from reason-string substring matching instead of a typed reconciliation outcome;
- legacy `RecoveryManager` shares one dictionary for operation op_id and result-commit task_id keys, allowing identity collisions;
- `LocalEventStore.verify()` verifies hash-chain structure but not event vocabulary/payload schema, so hash-valid unknown event types need a canonical schema blocker.

These are mapped to T33, T32 and T34. The contract now has a complete 4×5 outer/inner state matrix and fixes T08 to DUPLICATE_PREPARE. Confirmation rules require a cycle-scoped idempotency key, server-derived write set, expiry validation and transaction-bound post-state classification. `external_outcome_status` cannot be set by operator acknowledgement/ATTACH_EVIDENCE.

No runtime/test implementation changed. C05 remains design-only and not frozen.


### 2026-12-03 — C05 T41 duplicate terminal marker

Added source finding SRC-23: `journal_commit_inspector` checks `task not in active` before `task in terminal`, making its ordinary DUPLICATE_TERMINAL branch unreachable after the first terminal. Contract and test plan T41 require duplicate terminal → DUPLICATE_TERMINAL and terminal without prepare → TERMINAL_WITHOUT_PREPARE, with parity across inspectors. C05 acceptance matrix is now T01–T41. Design-only; no runtime/test implementation.


### 2026-12-03 — C05 second Grok review conditions reconciled

Recorded the seven follow-up conditions and expanded the C05 adversarial plan from T01–T41 to T01–T48. Contract §7.2 now specifies proof_version=1 and exact mandatory owner set cycle_state + scheduler; §8.3 scopes the matrix to ingest_result and requires strict accepted=True for APPLIED finalization; C05 external outcome remains UNKNOWN; §16 repeats the BEGIN IMMEDIATE snapshot barrier; §10 uses trusted server time for expiry; T05 has an exact refusal/review split; T08 is exactly DUPLICATE_PREPARE. Test ownership is mapped through T48. Contract §9.1 now includes the normative finding-code policy map and canonical request-digest rule. Documentation-only; no runtime or test implementation. C05 remains not frozen.


### 2026-12-03 — third Grok review: six conditions reconciled

Grok re-reviewed `brain-v2` at `3cd6ded27636e02cb909cca99dc11bb37f266cec`; verdict ACCEPT WITH CONDITIONS. The six remaining conditions and document-level fixes are recorded in `docs/ACA2_C05_GROK_REVIEW_RECONCILIATION_2026-12-03.md`.

Contract §7.2 now binds compensation proof to validator-computed live owner baselines persisted in `result_commit_prepared`; the abort marker cannot self-certify its baseline or after digest. The validator obtains the post-compensation owner snapshot under owner lock and the same SQLite write transaction, computes the digest itself, and accepts only exact digest equality plus the owner API's typed revision delta (0 unchanged or +2 for one mutation and one rollback). Reopened/reconstructed state cannot create proof.

Other corrections: §11 removes the `unless` exception and C05 always returns external outcome UNKNOWN; §6.3/§8.7 define cycle aggregation so IN_PROGRESS, review/refusal, finalization candidates and partial batches block CLEAN; §16 makes `accepted` strict-true only for ingest_result and absent for non-ingest; §9.1 has one RECOVERY_REFUSED default and disjoint cross-protocol review/refusal codes; §10 uses one SQLite UTC epoch-seconds timestamp and a strict integer expiry.

Test plan expanded from T01–T48 to T01–T53: T49 proof self-certification, T50 cycle aggregation/partial finalization, T51 kind-aware finalization, T52 closed finding-code registry, T53 strict SQLite expiry. Documentation-only. Runtime and test code unchanged; no tests run for these changes. C05 remains NOT FROZEN; `main` untouched.


### 2026-12-03 — T28 finding-code oracle consistency

A final cross-check caught T28 still using `CROSS_PROTOCOL_STATE_MISMATCH` as a blanket code for the entire matrix. Corrected contract and plan: terminal contradictions use refusal-only `CROSS_PROTOCOL_STATE_MISMATCH`; incomplete non-contradictory pairs use review-only `OUTER_INNER_STATE_INCOMPLETE` or `MISSING_NONTERMINAL_MARKER`. Also removed a duplicate `RESULT_ENVELOPE_OPERATION_MISMATCH` map entry and made expiry comparison use explicit UTC epoch-seconds names. Documentation-only; no runtime/test changes and no tests run.


### 2026-12-03 — compensation proof schema versus evidence classification

Separated malformed proof schema from missing/unverifiable compensation evidence: malformed types/version/extra owner/owner_type mismatch → RECOVERY_REFUSED; missing prepare baseline/owner, false restoration, producer-supplied after digest, wrong snapshot source, digest mismatch, invalid revision transition or reconstructed snapshot → UNRESOLVED_ABORT / REVIEW_REQUIRED. T42 updated to exact oracle; §9.1 map entries are disjoint. Documentation-only; no tests run.


### 2026-12-03 — final C05 policy-map wording cleanup

Removed the obsolete secondary fallback-code label from contract and test-plan wording. The only unknown/unregistered-code default is RECOVERY_REFUSED; T52 tests this rule. Exact T28 cross-protocol codes and T42 compensation-proof failure classes remain disjoint. Documentation-only; no runtime/test changes and no tests run.


### 2026-12-03 — C05 T01–T53 matrix/plan parity

A document-level ID audit found T27 missing from the detailed test plan and T49–T53 missing from the contract's formal matrix. Added T27's process-interruption-after-prepare fixture and copied T49–T53 into contract §18. Re-scanned both documents: all IDs T01–T53 are present in each. This checks documentation completeness only; no tests were executed and no runtime/test source changed.


### 2026-12-03 — T42 final proof-classification parity

Aligned contract and test-plan T42: malformed proof schema, invalid snapshot source or invalid typed revision transition → RECOVERY_REFUSED; missing/unverifiable baseline or live compensation evidence → UNRESOLVED_ABORT / REVIEW_REQUIRED. Contract §18 and test-plan §5.9 now match exactly.


### 2026-12-03 — fourth Grok review reconciled; owner-specific C05 proof

Grok re-reviewed `8e24cffb3c609056f6e46b9d0fe4488c9303cf97` and returned ACCEPT WITH CONDITIONS. Source re-read confirmed CognitiveStateManager exposes a runtime revision incremented by successful update_state calls, while AgentScheduler.snapshot() exposes no revision and restore_from_snapshot() is the available validated restore API. The prior shared 0/+2 rule was replaced with owner-specific proof: cycle_state uses checkpoint-content digest excluding runtime revision and typed update_state call receipts (0 or +2); scheduler uses complete snapshot digest and snapshot/restore_from_snapshot/snapshot verification with no synthetic revision. Explicit adapter mutexes must cover all relevant owner paths; SQLite locks do not substitute. Durable prepare must precede owner mutation; post-compensation live snapshots and abort append occur in one BEGIN IMMEDIATE transaction under both owner locks.

Also closed the remaining finding-code ambiguity with a normative one-code-per-cell T28 table; MISSING_NONTERMINAL_MARKER is T05-only and INCOMPLETE_SCAN has its own registry row. Proposal expiry is now server-generated at preview from one SQLite timestamp plus bounded server TTL; client expiry/TTL fields are rejected, and confirmation uses one SQLite timestamp with equality stale. T42/T49/T52/T53 and test ownership were updated. Documentation only: no runtime or test code changed; no tests run. C05 remains NOT FROZEN pending independent review. Proposed proof APIs/mutexes are not present in current runtime.


### 2026-12-03 — C05 owner/database lock-order invariant

Clarified global lock order for the proposed compensation protocol: acquire owner mutexes first (cycle_state then scheduler), then SQLite transaction; no code path may hold SQLite while waiting for an owner mutex. This prevents a lock-order inversion in the design. Mutexes are not present in current runtime; all relevant owner mutators must be routed through them before compensation can be proven.


### 2026-12-03 — scheduler compensation snapshot completeness

Source review found AgentScheduler.snapshot() omits _counter and _assignment_ids; release() removes an ID but keeps the counter monotonic, whereas restore_from_snapshot() recomputes the counter from remaining suffixes. Restoring after releasing the highest ID can therefore reissue that ID. C05 now requires versioned compensation_snapshot()/restore_compensation_snapshot() covering tasks, assignment IDs, counter and max_parallel, with a fresh digest check. T49 includes a released-highest-ID fixture. Lock coverage includes dependency_ready/status due to _refresh_blocked() mutations. Source-level finding only; no runtime/test code changed and no test reproduction run.


### 2026-12-03 — full owner snapshots bound to compensation markers

Clarified that result_commit_prepared persists each full canonical before-snapshot payload and validator-computed digest before mutation; result_commit_aborted persists live validator-observed after-snapshot payloads and computed digests. Recovery after reopen can validate stored bytes but cannot use reconstructed owners to create/repair proof. T42/T49 cover this binding. Documentation-only; no runtime/test source changed.


### 2026-12-03 — scheduler proof binds task graph and budget boundary

Expanded the proposed scheduler compensation snapshot with task_specs_digest over immutable TaskSpec fields. The ingest_result path must leave the referenced BudgetManager unchanged; any future budget mutation requires a separately owned proof. T49 now covers task-spec identity and the unchanged budget boundary. Documentation-only; no runtime/test code changed.


### 2026-12-03 — C05-SRC-24 recorded in source audit

Added C05-SRC-24 to the C05 source/policy audit: AgentScheduler.snapshot()/restore_from_snapshot() omit/lose monotonic allocator state after release of the highest assignment ID. The issue is recorded as a source-level state-coverage gap/potential future-behavior regression; no runtime reproduction or test execution is claimed. C05 contract/T49 now require a versioned full compensation snapshot with task-spec fingerprint, assignment IDs, counter and configuration guard.


### 2026-12-03 — C05-SRC-25/26 owner-lock closure

A fifth source pass re-read CognitiveStateManager, AgentScheduler, BudgetManager and result ingestion. C05-SRC-25 records that all five CognitiveStateManager mutators and its status/revision/checkpoint/snapshot reads must share one cycle_state mutex; update_state-only locking would permit unreceipted concurrent changes. C05-SRC-26 records that BudgetManager is independently mutable through consume/refund, while usage is publicly mutable and limits can be rebound. Scheduler locking and a final snapshot comparison alone do not close this race. The contract now requires a dedicated budget lock, API encapsulation, stable object identity and full snapshot equality, with global lock order cycle_state → scheduler → budget → SQLite. T54/T55 add concurrency, bypass and deadlock tests. Docs only; no runtime/test source changed; no tests run; C05 remains NOT FROZEN.


### 2026-12-03 — C05-SRC-27 nested-lock deadlock condition

Source call-graph review found nested scheduler calls (ready_tasks → dependency_ready → _refresh_blocked; assign/finish/cancel/status → _refresh_blocked) and BudgetManager.consume → check. Independent non-reentrant lock wrappers would self-deadlock. The contract now requires reentrant mutexes or private locked helpers; T56 exercises the nested call graph under a bounded timeout. Potential implementation hazard only; no runtime/test changes or tests run; C05 remains NOT FROZEN.


### 2026-12-03 — C05-SRC-28 scheduler configuration binding

Source review confirmed AgentScheduler.max_parallel and budget are public, directly rebindable attributes. A scheduler lock cannot serialize direct assignment; a changed budget reference invalidates identity proof and changed max_parallel invalidates the configuration guard. Contract requires read-only configuration for C05 or a lock-aware API unavailable during a compensation lease. T57 covers direct assignment, object swap and task-spec digest stability. Docs only; no tests run; C05 remains NOT FROZEN.


### 2026-12-03 — C05-SRC-29/30 outer lock lease and TOCTOU

Tracing `CycleRuntime.ingest_result()` → `_run()` → `ingest_agent_result()` revealed that outer `operation_prepared` is written before the mutation callback. Locking only inside result ingestion is too late; the owner lease must start before `_run()` and remain through inner markers, outer checkpoint persistence and outer terminal marker. The preconditions read by result ingestion must be revalidated from the exact locked snapshots before mutation. C05 contract and T58/T59 now specify this. No runtime/test source changed; no concurrency exploit run; C05 remains NOT FROZEN.


### 2026-12-03 — C05-SRC-31 one-time budget binding

Source review found CycleRuntime.__init__ directly assigns scheduler.budget when injecting a runtime-level BudgetManager. The immutable-reference contract must preserve this supported initialization path. C05 now specifies bind_budget_once() before task registration/runtime use, then a read-only property; T60 covers success and forbidden rebinds. No runtime/test source changed; C05 remains NOT FROZEN.


### 2026-12-03 — C05-SRC-32 runtime nested-lock call graph

The proposed outer lease spans CycleRuntime._run() and _persist_snapshot(), which call state.snapshot/revision, scheduler snapshot/configuration and BudgetManager.snapshot while owner locks are held. T56 was strengthened to exercise full ingestion success/compensation paths under bounded timeouts. Potential deadlock only; no implementation or runtime tests yet.


### 2026-12-03 — C05-SRC-33 runtime collaborator identity

CycleRuntime currently stores all collaborators as public rebindable attributes. The owner lease would be invalid if methods could be redirected to another state/scheduler/store/journal/budget mid-operation. Contract now requires read-only references and identity stability; scheduler-only budget construction resolves to one canonical runtime budget. T61 added. No runtime/test source changed; C05 remains NOT FROZEN.


### 2026-12-03 — C05-SRC-34 same-host multi-process ownership boundary

A source/architecture pass found that per-object owner mutexes cannot exclude a second process with independently constructed CycleRuntime/state/scheduler objects and a separate SQLite connection to the same database. SQLite serializes individual writes, not the in-memory owner mutations between _run() transaction boundaries. C05 now requires a local process ownership lease before owner locks and before outer operation prepare, automatic release on process termination, and mandatory recovery before a successor runtime mutates. T62 covers two-process exclusion, process-death release and successor recovery. This is a confirmed gap in the proposed lock boundary; no competing-process corruption was reproduced. No runtime/test code changed; C05 remains NOT FROZEN.


### C05 T62 lease lifecycle clarification (2026-12-03)

Specified the runtime ownership lease as a runtime-lifetime lease acquired in CycleRuntime construction before budget binding or any owner/SQLite mutation, held until explicit idempotent close()/context-manager exit, with mutation disabled after close. Added a process-local registry for same-process duplicate exclusion in addition to the OS cross-process lock. Successor runtimes must recover before mutation; process termination releases the OS lock. T62 now tests both same-process and cross-process exclusion. Documentation only; no runtime/test implementation changed.

### 2026-12-04 — C05-SRC-35 rejected preflight / missing inner envelope

A focused read of CycleRuntime.ingest_result() and ingest_agent_result() found that ordinary pre-mutation refusals (duplicate result, unregistered agent, assignment/dispatch mismatch or missing dispatch record) can return accepted=False before the inner result_commit_prepared marker. The outer adapter still commits the ingest_result operation when the reason string does not match its reconciliation substrings. This creates the forbidden COMMITTED (accepted=False) × absent pair, which the C05 §8.3 matrix classifies as RECOVERY_REFUSED. Recorded as C05-SRC-35 and mapped into T28's actual CycleRuntime adapter fixtures. Documentation-only; no runtime/test code changed and no test reproduction claimed. C05 remains NOT FROZEN pending independent review.


### 2026-12-04 — C05 T62 lock-order and independent-review refresh

Aligned T49, T55 and T58 with the complete global acquisition order `process_runtime_lease → cycle_state → scheduler → budget → SQLite` (commit `50f7b93b3106c7d58696576277ea83e0f75ddcb8`). Refreshed the reconciliation report and external review packet to identify the exact pending review target, current T01–T62 matrix, T62 lease lifecycle, and C05-SRC-35/T28 adapter review scope (commit `a788f26cd1e27a6c564a56f585d2db091a91373d`). Tightened T28's exact adapter oracle: pre-inner-envelope `accepted=False` refusals must produce the contract's exact refusal classification, keep cycle-level CLEAN blocked, prove zero owner mutation, and cannot be classified by reason-string substrings (commit `0126610b8b9128349ea823ede0bc198fa91617ac`). Documentation-only; no runtime or C05 test source changed. GitHub Actions runs for the first two commits succeeded; the run for `0126610` was still in progress at ledger update time. The 672-pass suite remains pre-C05 baseline only. C05 remains NOT FROZEN pending independent review; `main` untouched.


### 2026-12-04 — latest C05 documentation CI completion and review target correction

GitHub Actions run `47289844185` for `brain-v2` commit `6cbccee5efddc7aea8c1060590eb99cd39197147` completed successfully: `python -m pytest tests/ -x -q` → **672 passed in 12.87s**. This remains the pre-C05 runtime/test baseline; no C05 T01–T62 tests exist yet. Corrected the independent-review target to `0126610b8b9128349ea823ede0bc198fa91617ac`, because that is the commit containing the latest T28 adapter oracle and full current T01–T62 contract/test-plan target. The current review packet/reconciliation instructions follow in later docs-only commits. Verified `main` is restored to `22abb22696e66baac876e0e4cd0d2b581a41c8c2`; Pages deployment for that SHA completed successfully. No runtime/test code changed; C05 remains NOT FROZEN.


### 2026-12-04 — C05 T62 lifecycle, database identity and recovery-owner review closure pass

Continued source-to-contract review without starting implementation or delegating an interim task. Added SRC-36: explicit runtime close/context-manager lifecycle must be migrated across production and test callsites; shared fixtures and same-process successor tests otherwise leak the process-local lease. Added SRC-37: defined immutable opened-database identity as strict canonical path plus `(st_dev, st_ino)`, intentionally unifying hard-link aliases, rechecking path identity before protected operations and rejecting `:memory:` for cross-process mode. Added SRC-38: clarified that LocalEventStore connection PRAGMAs/schema bootstrap occur before CycleRuntime exists and are outside the runtime lease boundary; lease must precede all cycle-scoped writes/mutations. Added SRC-39: `recover()` currently reconstructs owners into RuntimeRecoveryReport but sets `_generation` without adopting them; a subsequent mutation can write through stale constructor-supplied owners. T62 and contract now require write authority to bind to the exact recovered owner graph and a post-recovery mutation-preservation test. Fixed literal newline formatting and expanded T62 caller migration coverage. Refreshed external review packet/reconciliation target to `e4a9f073182164f80be855887b6438dc4660c48f`, including SRC-36–39; no DeepSeek task is being issued until this section is complete. CI run `47398317511` for `e4a9f073182164f80be855887b6438dc4660c48f` completed successfully; documentation-only changes, **672 passing baseline tests**, not C05 coverage. No runtime or C05 test code changed; C05 remains NOT FROZEN pending independent review. `main` untouched.


### 2026-12-04 — C05-SRC-40 T62 prerequisite sequencing

A final dependency pass found that T49, T55 and T58 explicitly require the T62 runtime-lifetime lease to already be held, while the implementation sequence did not state that T62 must be built first. Added SRC-40 and corrected the contract/test-plan order: implement and validate the foundational T62 slice (canonical database identity, process-local registry, OS lock, fail-closed/exception-safe acquisition, close lifecycle and caller migration) before enabling T49/T55/T58; retain the complete two-process/process-death/successor-recovery T62 matrix as the final acceptance gate. Refreshed the external review packet and reconciliation target to `eaeadc4fe95f81be27581f7a1d2424acbce148f2`. No runtime or test code changed; C05 remains NOT FROZEN pending independent review; DeepSeek has not been given an interim task. `main` untouched.


### 2026-12-04 — C05-SRC-41 EvidenceValidator identity

A further owner-graph review found CycleRuntime accepts `evidence` and `validator` independently, while EvidenceValidator retains its own public `store` reference. `ingest_result()` validates against `validator.store`, but `_persist_snapshot()` serializes `runtime.evidence`; a mismatched pair can therefore validate against one evidence store and persist another. Added SRC-41, extended T61 to reject mismatched constructor objects and nested validator.store rebinding, and extended T62 recovery adoption to rebuild/adopt the validator against the exact recovered EvidenceStore before granting write authority. Refreshed independent-review target to `034d0d8a695222c6f5fbd95d9de341b195e3611d`. Documentation only; no runtime/test source changed. C05 remains NOT FROZEN; no DeepSeek task issued pending completion of this section. `main` untouched.


### 2026-12-04 — C05-SRC-41 validator/evidence identity tightened

Tightened the SRC-41 contract after checking EvidenceValidator.__init__(): if a validator is supplied, runtime.evidence must be non-None and `validator.store is runtime.evidence`; the validator's nested store reference must be immutable for the runtime lifetime. Recovery adoption must rebuild/adopt the validator against the exact restored EvidenceStore. T61 now includes validator-without-evidence and mismatched-store refusal cases, plus nested rebinding. Updated independent review target to `8faac9c0c660a45fa7f88f6b2526e67ad42b5fe5`; packet and reconciliation carry the new requirement. No runtime/test code changed; C05 remains NOT FROZEN; no DeepSeek task issued. `main` untouched.


### 2026-12-04 — C05 T62 validator adoption mapping

Completed the source mapping for SRC-41: `brain/evidence_validator.py` is now explicitly included in T62 because a resumed runtime must bind its validator to the exact recovered EvidenceStore. Refreshed the external review packet and reconciliation target to `cd520282a19cb18cbccff3da910e6de4469202b4`. No runtime or test code changed; C05 remains NOT FROZEN pending independent review; DeepSeek task remains on hold until this section is complete. `main` untouched.


### 2026-12-04 — C05 review snapshot CI verification

GitHub Actions run `47399608920` on `brain-v2` commit `ad24cf1a88d9cd4635582d9ad976cb3f3b782245` completed successfully: `python -m pytest tests/ -x -q` → **672 passed in 11.84s** (Python 3.12.16). Compared the subsequent review-documentation HEAD against the same source/test baseline: the six changed files are documentation only; no non-doc source or test files changed. This remains the repository baseline, not C05 T01–T62 coverage. Current independent review target is `cd520282a19cb18cbccff3da910e6de4469202b4`; the latest SRC-41 validator/evidence tightening is documentation-only after that target and is included in the review packet/reconciliation instructions. No C05 tests or runtime implementation exist; C05 remains NOT FROZEN. `main` untouched.
