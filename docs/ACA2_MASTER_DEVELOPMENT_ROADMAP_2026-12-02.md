# ACA 2.0 — Master Development Roadmap and Cycle Protocol

Date: 2026-12-02
Status: active planning baseline; implementation status is evidence-driven
Target branch: `brain-v2`
Repository constraints: `AGENTS.md` is authoritative

## 1. Mission

Build Alontito as a local-first, independently governed cognitive agent around the user's own model, not as a thin wrapper around a third-party runtime model. The architecture must support iterative understanding, retrieval, reasoning, planning, controlled delegation, execution, verification, reflection, memory, multimodal evidence and measured self-development.

This roadmap is a target architecture, not a claim that every target module exists. Current source must be inspected before implementation or renaming.

## 2. Hard constraints

1. Work only on `brain-v2`; never modify `main` (it deploys GitHub Pages).
2. Respect `AGENTS.md`: local-only runtime, no cloud services, no third-party runtime model, no game/Roblox code, no secrets or runtime state in git.
3. `own` is the only runtime answering model. `teacher` is restricted to training-example generation; `offline` must remain honest when the own model is unavailable.
4. No generated code is auto-executed. AST validation is not a sandbox; skill synthesis remains disabled until a genuine isolation boundary is designed and tested.
5. External work is never replayed during recovery. A record of an operation is not proof of its external outcome.
6. Evidence provenance and uncertainty must survive context compression, memory promotion, checkpoints and agent handoffs.
7. Same-model agents are not independent evidence. Their outputs are hypotheses/reviews, not independent corroboration.
8. Critical actions and use of private/account data or the user's identity/style in cognitive development require clear scope and explicit user permission/confirmation.
9. Every autonomous loop has finite time, call, token/step, retry and concurrency budgets; checkpoints and cancellation are first-class.
10. No module is considered integrated because its file exists. Integration requires explicit wiring and end-to-end tests.

## 3. Development cycle protocol

Every cycle MUST follow these stages:

1. Baseline: record branch/head, working assumptions, existing tests and relevant file hashes.
2. Inventory: inspect source, tests, callers, imports, persistence formats and public APIs.
3. Problem statement: one primary problem, measurable acceptance criteria and explicit non-goals.
4. Architecture decision: define owner, contract, inputs, outputs, state transitions, failure semantics and provenance.
5. Compatibility review: identify legacy callers, serialization/schema impact, migration and rollback.
6. Implementation plan: smallest safe patch sequence; avoid broad rewrites.
7. Implementation: minimal changes; preserve backwards compatibility unless a migration is approved.
8. Tests: unit, property/model-based, integration, regression, negative, concurrency and crash tests as appropriate.
9. Adversarial review: malformed input, stale state, duplicate calls, partial writes, cancellation, budget exhaustion and uncertain outcomes.
10. Verification: run tests in an actual environment where available; otherwise label them authored/unexecuted.
11. Documentation: update module contract, architecture map, risk register and this cycle ledger.
12. Commit/read-back: commit only to `brain-v2`; fetch changed files and branch head after writes.
13. Gate: mark DONE only when acceptance evidence exists; otherwise BLOCKED / PARTIAL / DESIGN_ONLY.

Required cycle record:
- cycle ID/title/status/owner/date/base commit;
- goal and non-goals;
- source files and callers inspected;
- modules/files changed;
- contracts and decisions;
- schema/API compatibility;
- tests added and tests actually executed;
- evidence (commit, output, read-back);
- risks, unresolved issues and next dependency.

## 4. Target module map and contracts

### A. Cognitive kernel
- TaskIngress: normalize incoming task and attach request identity.
- IntentRouter: classify intent, risk, domain, required capabilities and effort.
- CognitiveStateManager: authoritative typed task state with revision/CAS.
- CycleController: own lifecycle and legal transitions.
- CoordinatorRegistry / AgentScheduler: route and reserve bounded work; no hidden execution.
- BudgetManager / ResourceGovernor: enforce finite budgets at the actual consumption boundary.
- CheckpointManager / CompletionManager: durable recovery point and evidence-based completion.
- Cancellation and timeout semantics: explicit terminal/interrupted states.

### B. Understanding and context
- Iterative understanding: initial interpretation, missing-information detection, retrieval-informed revision, final goal/constraint check.
- Context Engine: deterministic candidate selection, provenance-preserving compression, token budget, deduplication and restoration.
- Active Topic Memory: topic identity, relevance decay and controlled topic switch; the proposed two-unrelated-request expiry must be validated against user experience before implementation.
- Context must distinguish user-provided facts, retrieved sources, model hypotheses and stale summaries.

### C. Memory and knowledge
- Working, episodic, semantic, procedural and self-model memory.
- SQLite/event log as durable local source of truth; vector index is rebuildable/derived, never sole authority.
- Knowledge Graph: entities, typed relations, provenance, confidence, temporal validity, contradiction and navigable exploration.
- Memory write pipeline: candidate -> validation -> user permission where needed -> durable record -> indexing -> audit.
- Consolidation may nominate merges/promotions but must not silently upgrade evidence or erase source history.

### D. Evidence and reasoning
- Claim records bind each claim to evidence references, assumptions and uncertainty.
- Evidence lifecycle and transition rules are explicit; missing evidence is not support.
- Reasoning produces hypotheses and alternatives with provenance and confidence; critique cannot silently overwrite a valid draft.
- Debate is bounded and does not manufacture independence between agents sharing a model/source.
- Four-stage verification target: schema/logic, evidence/provenance, constraints/safety, goal/completion.

### E. Planning, agents and execution
- Planning decomposes goals into a validated dependency graph with success criteria.
- Scheduler enforces 1–5 adaptive slots only when budgets and agent limits permit.
- AgentResult contract includes identity, task, status, claims, evidence_refs, assumptions, uncertainties, confidence and bounded artifacts.
- Coordinators are domain routers; roles include researcher, analyst, planner, critic, evaluator, executor, teacher, reflector, memory agent and visual observer roles.
- Execution is a separate permission-gated boundary; planning or reservation is not execution.
- External side effects require idempotency, explicit authorization and durable receipts; recovery never repeats them.

### F. Verification, learning and model
- Completion is criteria-based and revalidates current evidence, task state and unresolved findings.
- Reflection records concise lessons with evidence, not private chain-of-thought.
- Learning candidates require evaluation against frozen datasets and regression suites.
- Promotion gate requires measurable improvement, safety/regression checks and rollback.
- ModelGateway keeps own/teacher/offline roles strictly separated and local-only.

### G. Multimodal perception and autonomy
- Perception adapters produce typed observations with source, timestamp, extraction method and uncertainty.
- OCR/visual structure outputs are observations, not unquestionable facts.
- Autonomous routines are scheduled, bounded, observable and cancellable.
- Self-development proposes one measurable change at a time; no self-modification bypasses tests, permission or promotion gates.

### H. Operator, privacy and safety
- Read-only inspect/diagnose/preview before any state-changing reconciliation.
- Typed, narrowly scoped decisions; append-only audit events; idempotency and stale-preview rejection.
- No arbitrary SQL/state patch endpoint.
- Private/account data and identity/style use require an explicit permission scope before being used in cognitive task/development cycles.
- User-facing explanations distinguish completed, attempted, inferred, unverified and externally confirmed outcomes.

## 5. Ordered cycle program

| Cycle | Name | Exit condition |
|---|---|---|
| C00 | Repository baseline and source map | Verified file/caller/test map; gaps and branch baseline recorded |
| C01 | Contracts and ownership audit | One canonical contract per shared concept; schema/version rules |
| C02 | Kernel lifecycle integration | One authoritative state/lifecycle owner; legal transition tests |
| C03 | Runtime durability and recovery | One recovery authority; durable state, evidence, checkpoint and journal invariants |
| C04 | Claims and evidence binding | Every supported claim resolves to valid current evidence |
| C05 | Operator reconciliation | Preview/confirm workflow with stale refusal and append-only decision history |
| C06 | Context Engine integration | Context assembled within budget with provenance retained |
| C07 | Active Topic Memory | Topic switching/expiry tested without accidental context loss |
| C08 | Layered Memory | Memory types, lifecycle, persistence and retrieval integrated |
| C09 | Knowledge Graph | Provenance-aware entities/edges, search and explorer contract |
| C10 | Iterative Understanding | Understanding revisited after retrieval and before completion |
| C11 | Reasoning Engine | Bounded hypotheses, analysis, critique and revision |
| C12 | Planning and Scheduling | Plans map to validated DAGs and budgeted scheduling |
| C13 | Multi-Agent Coordination | Agent/coordinator contracts integrated with evidence and scheduler |
| C14 | Permissioned Execution | Actions separated from reasoning; explicit approval and receipts |
| C15 | Verification and Completion | Four-stage verification and live evidence-based completion |
| C16 | Reflection and Learning | Measured lessons; no unsupported self-improvement claims |
| C17 | Evaluation and Promotion | Frozen benchmark, regression/safety gates and rollback |
| C18 | Own Model Integration | Own local model connected through stable cognitive contracts |
| C19 | Multimodal Perception | Typed observations for image/audio/file inputs with provenance |
| C20 | Autonomy and Self-Development | Bounded routines, one-change experiments, cancellation and rollback |
| C21 | End-to-End Hardening | Cross-module, adversarial, concurrency, crash and usability validation |

Cycles may contain subcycles. Dependencies may be researched in parallel, but integration is gated by prerequisites.

## 6. Current source observations (initial, not a complete audit)

Read-back on `brain-v2` confirmed:
- `brain/cognition.py`: effort routing, heuristic decomposition, plan/draft/critique flow and numeric grounding exist. This is a useful runtime scaffold, not yet proof of the full 9-stage cognitive loop.
- `alontito/model.py`: ModelGateway separates own/teacher/offline and validates local/private endpoints. Preserve this boundary.
- `brain/autonomy.py`: measurement and bounded self-development routines exist; actual metrics and persistence semantics require deeper audit.
- `brain/consolidation.py`: fact deduplication, contradiction marking and decay exist; audit mutation/history behavior before integrating with a new layered memory.
- `brain/task_planner.py`: heuristic task templates and lesson-parameter reuse exist; it is not the same as the typed DAG scheduler in ACA2 foundations.
- `brain/skill_synthesis.py`: generated code is deliberately not loaded; synthesis currently refuses because safe isolation is not implemented. Do not remove this refusal as a shortcut.
- ACA2 typed kernel/scheduler/runtime work is documented in the development ledger and Mission 4/5 documents. Source-level integration and current exact file paths still need a complete C00 inventory.
- Mission 4 report states 670 tests passed in the agent's recorded run; this session did not independently execute that suite.

These observations are limited to files read during this planning pass. Do not extrapolate them to unseen modules.

## 7. Immediate work: C00 then C05 source audit

C00 is the next active cycle. Inspect:
- all files under `brain/` and ACA2-specific modules;
- `tests/` corresponding to kernel, runtime, recovery, evidence, context, scheduler and agent contracts;
- import/caller graph from `alontito.py`, application entry points and model gateway;
- SQLite schema/version/migration paths and serialization formats;
- `AGENTS.md`, `MODEL.md`, architecture docs and cycle ledger.

Produce:
1. exact file inventory with purpose and current status;
2. implemented / partial / design-only / absent matrix;
3. duplicate or competing authorities (especially lifecycle, state, recovery, memory and model access);
4. public API and import/caller graph;
5. test coverage matrix and unexecuted tests;
6. data/privacy/permission boundaries;
7. prioritized gaps and a minimal safe integration plan.

Then execute C05's Mission 5 source audit: enumerate every recovery entry point and caller, compare legacy and CycleRuntime trust models, build finding-to-resolution policy matrix, and recommend one canonical recovery authority. Do not implement mutating reconciliation until this matrix and source map are reviewed.

## 8. Definition of done for the whole brain

The system is not considered complete until:
- a user request can traverse understanding -> context/retrieval -> reasoning -> plan -> permissioned execution -> verification -> reflection;
- every material claim and memory item has provenance and uncertainty;
- state and memory survive restart with validated recovery;
- multi-agent execution is bounded and results are schema-validated;
- external actions cannot be replayed during recovery;
- the user can inspect memory/knowledge graph and correct records;
- privacy permissions, critical-action confirmations and local-only constraints are enforced;
- self-development is measured, reversible and promotion-gated;
- end-to-end tests cover normal, ambiguous, malformed, interrupted and adversarial flows;
- documentation and code describe the same actual behavior.

## 9. Status vocabulary

- IMPLEMENTED: source exists and relevant tests have actually been executed successfully.
- PARTIAL: some behavior exists but integration/coverage/constraints remain incomplete.
- DESIGN_ONLY: specification exists; no implementation evidence.
- UNVERIFIED: source or test result has not been inspected/executed.
- BLOCKED: dependency or safety condition prevents progress.
- DEPRECATED: replacement is integrated and migration/compatibility is complete.

Never promote DESIGN_ONLY or UNVERIFIED to IMPLEMENTED based on an agent's narrative alone.


## 10. C00 audit checkpoint and specialist delegation

The first source-audit pass is recorded in `docs/ACA2_C00_SOURCE_AUDIT_WORKING_REPORT_2026-12-02.md`.

Status is **PARTIAL**, not DONE. It confirms the current source inventory for the ACA2 `brain/` foundation and selected tests, identifies the split recovery authorities and overlapping scheduler implementations, and records the observed implementation gaps. Exhaustive import/caller tracing, application composition, SQLite schema/migration comparison and full recovery call-site inventory remain required before C00 closes.

Specialist work is governed by `docs/ACA2_AGENT_DELEGATION_PROTOCOL_2026-12-02.md`. Use Manus only for a defined rigged 3D asset, Genspark only for a defined photographic asset, Gemini for review of source supplied inline, and Grok for bounded adversarial review of a concrete diff. DeepSeek is not assigned link-dependent work. None of these tools is a prerequisite for the current Python source audit or integration work.

New source findings to carry into C01/C05:
- `TaskScheduler` and `AgentScheduler` are overlapping scheduler implementations with different contracts.
- `AgentDescriptor.max_concurrent_tasks` is validated but not enforced by the inspected dispatch planner.
- `CycleRuntime.recover()`, legacy `RecoveryManager.recover()` and `recovery_audit.audit_recovery_path()` remain distinct recovery/reconciliation paths.
- A dedicated Knowledge Graph and Active Topic Memory implementation were not present in the inspected `brain/` tree.
- The current `ContextEngine` is a deterministic selector with approximate token estimates, not the complete target context pipeline.


### C00 second-pass findings (2026-12-02)

- The live app startup path and answer path remain legacy; ACA2 `CycleRuntime` and recovery are not wired into the production agent request lifecycle.
- The inspected recovery callsites are split between `CycleRuntime.recover()` (runtime/tests) and `RecoveryManager.recover()` (legacy audit/tests). The audit composition defaults to the legacy manager.
- `TaskScheduler` and `AgentScheduler` overlap but differ in API and persistence shape. Preserve compatibility until consumers are fully traced.
- `AgentDescriptor.max_concurrent_tasks` is not enforced by the inspected dispatch path; only global scheduler parallel slots are enforced.
- Legacy JSON/JSONL, ExperienceMemory SQLite, LearningEngine SQLite and ACA2 event-store SQLite have separate schemas. No central schema migration registry or legacy-to-ACA2 migration path was identified.
- The branch tree inspected did not contain `.github/workflows/`; no repository-owned CI test baseline was available. C00 cannot close without a reproducible test run.


### Production entrypoint confirmation

The terminal and Pult launch paths have now both been traced. `alontito.py` starts `alontito.app.App`; `alontito_launcher.py` starts `pult/server.py`, whose `AgentBinding` constructs the same legacy `alontito.agent.Agent`. The request path still uses `brain.cognition.CognitiveCore` and the own-model gateway. The separate `alontito.brain.Brain` is a legacy reflection/summary helper, not the ACA2 cognitive kernel. ACA2 integration therefore requires an explicit adapter and staged replacement of the actual Agent request path.


## C00 continuation — first-pass import graph and persistence reliability review (2026-12-02)

- Counted the recursive Python tree at branch head 3391b41ef8fbd54214b85efe05be403ba108e052: 157 Python files total, comprising 84 non-test source files and 73 test/support files.
- Completed a first-pass static import extraction across all 84 non-test Python files, including terminal/Pult, brain, model, evaluation, training and tool entrypoints. This is not runtime proof: conditional imports, dynamic loaders and attribute-level callers remain to be traced.
- Confirmed cross-layer dependencies brain.autonomy → alontito.selfdev and brain.consolidation → alontito.memory, while legacy alontito.agent also imports brain cognition/autonomy/learning/experience modules. Do not treat brain/ as a cleanly isolated replacement boundary.
- Identified three additional persistence risks for follow-up: legacy JSON VERSION=1 is not enforced by the loader; ExperienceMemory/LearningEngine default paths are relative to process working directory; approved JSONL export and SQLite exported-flag update are not one atomic transaction and may duplicate on a crash between the two writes. These are source-level findings, not reproduced runtime failures.
- No code or tests changed/run. C00 remains PARTIAL. Next: finish dynamic/caller tracing, validate serialization/version compatibility, inspect launch working directories and obtain an actual Python test environment. C05 and Mission 5 mutation remain blocked until C00 closes.


## C00 continuation — dynamic loader and runtime caller verification (2026-12-02)

- Inspected all non-test Python source files for references to CycleRuntime, CognitiveStateManager, AgentScheduler, ContextEngine, RecoveryManager, OpusLocalCore, NeuroLab and VoiceInterface, then inspected the dynamic-loading sites.
- No production caller/constructor for CycleRuntime, OpusLocalCore, NeuroLab or VoiceInterface was found outside their own source modules. CycleRuntime is internally composed and tested, but remains unwired from the inspected Agent/App/Pult request path.
- Confirmed generated Python loaders remain fail-closed: SkillSynthesizer and OpusLocalCore refuse creation/loading/registration; omni_link only checks optional package availability; desktop_pet launches its own explicit child script, not generated tools.
- CycleCheckpoint has strict revision=1 validation; RecoveryManager rejects unsupported checkpoint revisions. Nested state/event payloads remain open dictionaries and the journal event envelope has no separate event-schema migration registry.
- Corrected the working-directory assessment: standard .bat launchers cd to the project root and alontito_launcher.py starts Pult with cwd=ROOT, so relative persistence paths are stable in supported launch paths. Arbitrary direct Python invocation from another working directory remains a latent split-store risk.
- No runtime source changed and no tests ran. C00 remains PARTIAL; remaining work is policy/caller reconciliation, serialization evolution and reproducible test execution.


## C00 continuation — checkpoint serialization and test-tooling contract (2026-12-02)

- Verified CycleCheckpoint revision handling: CONTRACT_VERSION=1 is enforced by construction/from_dict; both recovery implementations validate checkpoints through this contract. EvidenceRecord status/timestamp validation and durable evidence checksums are also present.
- Remaining compatibility boundary: nested checkpoint state, runtime extras, evidence metadata and general journal event payloads are dictionaries; no separate event-schema version/migration registry was found. Future payload evolution needs explicit compatibility tests and migrations.
- Test reproducibility gap: requirements.txt and requirements-training.txt do not declare pytest, and no requirements-dev.txt or pyproject.toml/test dependency manifest exists in the branch tree, although the prescribed suite command uses pytest and tests import it.
- No tests run and no runtime code changed. C00 remains PARTIAL pending a reproducible test dependency/environment and final recovery/data-compatibility review.


## C00 continuation — failed result-compensation marker gap (2026-12-02)

- Source trace: result_ingestion writes result_commit_aborted with compensation_succeeded=false when receipt rollback fails after scheduler.finish() fails. The outer CycleRuntime operation correctly marks needs_reconciliation and remains APPLIED.
- Legacy RecoveryManager currently closes every result_commit_aborted envelope without validating compensation_succeeded. journal_integrity._envelope_issues and journal_commit_inspector validate marker sequencing only and do not interpret this boolean. recovery_audit defaults to the legacy RecoveryManager. This can hide the explicit failed-compensation signal in the recovery candidate even though independent state/scheduler checks may still detect divergence.
- No failure-injection test was found for failed compensation, nor for missing/malformed compensation_succeeded. Required policy: only strict true is a confirmed compensation; false/missing/malformed must remain unresolved and block clean recovery classification.
- Added the finding and required tests to the C00 report. Do not patch during C00; carry into C05 recovery-authority/policy audit. No runtime source changed and no tests ran. C00 remains PARTIAL.


### Compensation finding — test coverage correction

- The repository DOES contain `tests/test_result_ingestion_compensation.py::test_compensation_failure_is_explicit`, which injects scheduler.finish() failure plus receipt rollback failure and verifies the surviving receipt/review-required result. The gap is downstream recovery interpretation: no test passes that journal through RecoveryManager, journal_commit_inspector or recovery_audit and asserts false/missing/malformed compensation flags remain unresolved.
- The composed recovery_audit also performs state/scheduler integrity checks; the existing failure fixture's receipt + RUNNING scheduler divergence should be caught there. Do not claim that the composed audit reports the whole case clean. The confirmed defect is narrower: RecoveryManager and the journal sequence inspector discard a safety-relevant compensation outcome when classifying the terminal abort marker.
- C00 report was corrected to reflect this existing test. Report correction commit: 9f490c52a723befc9821fd26d2de918bd2a037bb.


## C00 continuation — test discovery defect (2026-12-02)

- Source inspection found two test methods in `tests/test_local_event_store.py` defined inside the module-level `if __name__ == "__main__":` suite, after `unittest.main()`: `test_event_cursor_global_and_cycle_scoped` and `test_event_cursor_validation`. Under pytest import they are not defined, so they cannot be collected. Direct script execution invokes unittest.main() before reaching those definitions.
- This is a confirmed test-discovery defect, not a test failure result. The audit did not move the tests or run collection. Add a targeted collection check after moving them into the test class/top-level scope.
- C00 report commit: 99d87bbb551f38e0e3386ce2a99c2b35845e8d21.


### Test discovery scan completion

- Scanned all 73 Python files under `tests/` for test methods defined beneath a module-level `if __name__ == "__main__":` guard. Only the two already recorded in `tests/test_local_event_store.py` were found. No other matching hidden test definitions were detected by this static pattern scan.
- C00 report update: 8385d0340cb66f4f0217ed9a6bd385fe6ddf45f9.


## C00 continuation — recovery protocol cardinality mismatch

- `recovery_protocol.STEPS` and its module contract require exactly one occurrence of each named step. `CycleRuntime.recover()` currently appends a `decide/FINALIZED` step inside the loop over every safe APPLIED finalization candidate. Multiple candidates therefore yield duplicate `decide` entries; `ordered()` sorts but does not deduplicate.
- Existing tests cover the exact step list for a clean cycle and one finalized operation, but not multiple finalization candidates. Required fix/test: aggregate finalized operation IDs and emit one terminal decision step reflecting the aggregate result; test at least two candidates and assert every protocol step appears exactly once.
- C00 report commit: bccd51cee42b8c6453cfccf5502c5021bce6bf42.


## C00 continuation — malformed checkpoint contract findings

- `CycleCheckpoint.__post_init__()` compares `revision` to `CONTRACT_VERSION` without excluding bool. Since Python `True == 1`, a boolean schema revision is accepted as revision 1. Add strict non-bool integer validation and negative contract/recovery tests.
- `CycleRuntime._validate_snapshot()` performs set membership on dispatch `task_id` and `status` before validating their types. Unhashable malformed values can raise `TypeError`; `CycleRuntime.recover()` does not catch exceptions from this validator, so it may escape instead of returning a typed fail-closed report. Validate fields before membership/indexing and add malformed-type recovery tests.
- C00 report commit: f4a5d254c3ca5beb329bbad7a9c9fda9d83cab7a.


### C00 additional recovery-contract findings — result-commit aborts

- `result_commit_aborted` carries a compensation outcome. Legacy `RecoveryManager` currently closes all aborts without checking it; both journal inspectors ignore the outcome field. Strict `compensation_succeeded is True` must be required before classifying rollback as complete. False, missing, or malformed values must remain unresolved.
- The two inspectors disagree on retry semantics: `journal_integrity._envelope_issues()` permits a new prepare after an abort, while `journal_commit_inspector` rejects any prepare after any terminal marker. The ingestion boundary permits retry after successful receipt compensation. Consolidate transition validation and add parity tests.
- Existing ingestion tests cover both compensation success and failure; missing tests are downstream inspector/recovery/audit behavior, not the initial failure injection.
- No runtime changes or tests in this pass. C00 remains PARTIAL.


### C00 additional finding — malformed result status coerced to FAILED

- `CycleRuntime._validate_snapshot()` and `inspect_result_commit()` both convert receipt status with `str(...).casefold()`; missing, non-string and unknown values therefore become an ordinary FAILED outcome. A malformed receipt paired with scheduler FAILED may pass these checks.
- Recovery must validate the serialized receipt status against a non-empty explicit vocabulary before deriving scheduler outcome. Add missing/null/list/dict/unknown adversarial cases. Normal AgentResult validation is not a substitute for persisted-state validation.
- No runtime changes or tests in this pass; C00 remains PARTIAL.


### C00 additional finding — operation row request identity is not bound to journal payload

- `verify_operation_journal()` checks operation marker counts/sequences and state, but does not recompute the row's `request_hash` from `kind + request`, nor compare `operation_prepared` payload kind/hash with the row. Later markers' kind fields are not checked either.
- The journal hash chain protects event payloads, not separate mutable SQLite operation-row fields. A changed operation request/kind can therefore evade this specific verifier if sequence/state columns remain consistent. This is a source-level gap; no tampering test was executed.
- Required: validate stored request/result shape, recompute request hash, compare all marker identities and kinds, and add table-only mutation tests. C00 remains PARTIAL; no runtime changes/tests in this pass.


### C00 additional finding — legacy checkpoint payload is not bound to journal anchor

- `load_checkpoint()` verifies the journal chain and that the stored anchor hash matches the event at `seq`, but it does not checksum `checkpoints.payload`. The event hash authenticates the journal event, not the separate checkpoint payload column.
- A valid-schema table-only payload change can therefore be returned to legacy `RecoveryManager` without an integrity error. The newer `runtime_checkpoints` path has a payload checksum, but does not protect the legacy table.
- Existing tests cover event tampering/anchor checks and invalid checkpoint schema, not valid-schema payload-only substitution. Add a versioned payload checksum or retire legacy replay during recovery unification; include a fail-closed tampering test. No runtime changes/tests in this pass.


### C00 additional finding — durable evidence rows are not bound to journal history

- `load_evidence()` checks payload identity and payload-vs-row checksum only. It does not compare `recorded_seq` or the final row checksum/status with the `evidence_recorded` / `evidence_updated` event chain. Legacy replay checks marker shape/ID but does not bind markers to evidence rows either.
- A row payload and its row checksum changed together can evade this local check while journal checksum history remains unchanged. This is a source-level gap; no tampering test was executed.
- Add an evidence-journal verifier that validates initial record marker, ordered update checksum/status transitions, and final row state; test missing/duplicate/malformed markers and table-only row mutation. No runtime changes/tests in this pass.


### C00 additional finding — operator-facing audit omits operation-table integrity

- `CycleRuntime.recover()` calls `verify_operation_journal()`, but `recovery_audit.audit_recovery_path()` composes legacy `RecoveryManager`, result-commit sequence inspection and cycle checks without calling the operation-table verifier or reading `LocalEventStore.operations()`.
- Therefore the operator-facing audit can be ready for review without validating operation row ↔ journal marker parity. Existing audit tests use a fake store/manager and cannot cover this.
- The unified audit must compose one authoritative operation verifier (plus evidence-journal verifier) and fail closed when unavailable. Add mismatched row/marker composition tests. No runtime changes/tests in this pass.


### C00 additional finding — dual checkpoint readers do not verify parity

- Positive finding: the current CycleRuntime._persist_snapshot() path calls save_runtime_checkpoint() with its default legacy_checkpoint=True. That store method writes evidence markers/rows, the legacy checkpoint and the checksummed runtime checkpoint inside one SQLite transaction. Operation markers/rows and evidence markers/rows are also transactionally paired; SQLite is configured with synchronous=FULL (not a proof of power-loss safety).
- Architectural gap: CycleRuntime.recover() reads runtime_checkpoints; legacy RecoveryManager.recover() reads checkpoints. Neither cross-validates the two rows when both exist. Normal writer atomicity reduces routine divergence, but migration/manual table corruption or an explicit legacy_checkpoint=False write can leave readers with different candidate state.
- C05 must retire the legacy path/table or define a parity verifier during migration; test divergent rows and the opt-out mode if retained. No runtime changes/tests in this pass.

### C00 confirmation — legacy recovery does not replay external work

- RecoveryManager replays only the explicit local-state allowlist (state_patch, steps_updated, evidence_ids_updated, budget_snapshot_updated, lifecycle_transition). Operation/evidence markers are metadata; unknown event types raise ReplayError.
- Existing tests include rejection of execute_external and reconciliation requirement for an EXECUTING checkpoint. No agent/tool/network/external-effect invocation appears in the inspected recovery implementation.
- This is source-level confirmation, not a repository-wide callsite closure or a test run by ChatGPT.


### C00 continuation — recovery audit extension (2026-12-03)

The current source pass adds confirmed findings 3N–3R in the C00 source audit report:

- RecoveryManager and the two result-commit inspectors do not share abort/compensation semantics; only one inspector allows retry after abort, and none validates strict `compensation_succeeded is True`.
- Operation-journal verification does not recompute the operation request hash or compare marker kind/hash payloads with the operation row.
- RecoveryAudit defaults to legacy RecoveryManager and omits operation-table and evidence-journal verification.
- Evidence writes are transactionally paired with journal markers, but evidence reads validate only row-local checksum and identity, not the full marker checksum chain.
- Multiple safe APPLIED finalization candidates can produce duplicate `decide` protocol steps.

C00 stays PARTIAL: full repository-wide caller inventory and a reproducible test run are outstanding. No runtime code/tests changed.


### C00 caller inventory — static pass completed (2026-12-03)

- Scanned all 157 Python files in `brain-v2`: 84 non-test source files and 73 test files.
- Direct production-source recovery/checkpoint/evidence call patterns occur only in `brain/cycle_runtime.py`, `brain/journal_integrity.py`, `brain/local_event_store.py`, `brain/recovery_audit.py`, `brain/recovery_manager.py`, `brain/recovery_protocol.py`, and `brain/runtime_reconciliation.py`.
- No other production Python file matched the audited symbol set. Terminal/Pult live entrypoint files were included and do not instantiate either recovery service.
- Static inventory is complete for the searched Python symbols. Dynamic imports/reflection, non-Python callers and test execution are outside this conclusion.
- C00 remains PARTIAL / TEST BASELINE BLOCKED: no reproducible test run by ChatGPT; no dedicated dev/test dependency manifest.
- External review source packet: `docs/ACA2_C00_RECOVERY_SOURCE_PACKET_FOR_EXTERNAL_REVIEW_2026-12-03.md`.


### C00 test baseline setup (2026-12-03)

The missing test dependency/CI path has been addressed on `brain-v2`: added `requirements-dev.txt` (includes app requirements and pytest), a branch-scoped GitHub Actions workflow for `python -m pytest tests/ -x -q`, corrected README's stale synthesis/test instructions, and restored pytest collection of two event-cursor tests previously nested under the script guard.

Workflow run 3 is pending at commit `5d4c68ab6e40c1c60f0a437ac1f1297fcb115f09`. Do not mark the test baseline green until the completed run and exact test summary are read back.


### C00 closure (2026-12-03)

C00 is now COMPLETE as an audit/baseline cycle. All 157 Python files were scanned for the recovery/checkpoint/evidence caller set (84 source files, 73 test files), the recovery/persistence source review was recorded, and GitHub Actions run 3 passed the full prescribed suite: **672 passed in 13.65s** on Python 3.12.16.

This is not a claim that C05 recovery defects are fixed. Findings 3N–3R remain open and are carried into C05 source/policy audit. No runtime code changed in C00; one test collection defect was fixed.


### C05 source/policy audit and contract prepared (2026-12-03)

C00 is closed. C05 source/policy audit is now documented in `docs/ACA2_C05_SOURCE_POLICY_AUDIT_2026-12-03.md`; the proposed contract is in `docs/ACA2_C05_RECOVERY_INTEGRITY_CONTRACT_2026-12-03.md`.

The audit identifies split recovery authority, RecoveryAudit omission of operation/evidence verifiers, incomplete operation-row/journal binding, compensation/retry policy disagreement, shallow legacy envelope accounting, evidence history gaps, checkpoint parity/anchor gaps, malformed status/type handling, multiple decide steps, and audit snapshot identity binding. Positive atomic write properties and no-external-replay boundaries are preserved.

The contract is design-only. No C05 runtime code has been changed. Next gate: independent adversarial review of the exact `brain-v2` branch and contract; reconcile review findings against source, then freeze policy/test matrix before implementation.


### C05 external review packet prepared (2026-12-03)

Added `docs/ACA2_C05_EXTERNAL_REVIEW_PACKET_2026-12-03.md`. It identifies the public repository's non-default review branch `brain-v2`, exact revision, branch-specific source links, current contract/audit, relevant tests, and the verified 672-test CI baseline. The previous external reviewer searched the default branch; this packet explicitly corrects that access path.

Next gate: independent adversarial review only. No C05 runtime implementation until the review is reconciled and the finding/policy matrix is frozen.


### C05 audit refinement — result-ingestion owner compensation (2026-12-03)

A deeper review of `AgentScheduler.finish()`, `ingest_agent_result()` and `CycleRuntime._run()` added findings C05-SRC-15–18:
- compensation success currently describes receipt rollback, not verified restoration of every owner;
- scheduler.finish mutates task state before refreshing dependents; if it raises after mutation, cycle state rollback does not restore or compare the scheduler;
- scheduler task state is reconstructed from cycle dispatch records; the durable runtime checkpoint stores only scheduler max_parallel in extras;
- the inner result-commit envelope is not linked to the outer `ingest_result` operation ID/request digest;
- outer operation COMMITTED can represent a durably recorded rejected command, so outer operation state and inner result envelope need an explicit cross-protocol matrix.

The contract was initially expanded to 30 cases. Following Grok's independent ACCEPT WITH CONDITIONS review, it now requires versioned per-owner compensation proof (historical booleans remain untrusted), a complete outer/inner protocol matrix, cycle-scoped idempotency, expiry-bound confirmation, server-derived write sets, and a 41-case adversarial matrix. No runtime code changed.


### C05 contract refinement — autonomous finalization and retry identity (2026-12-03)

The contract now explicitly preserves the autonomy requirement: clean inspection is silent; deterministic bookkeeping finalization may run through a separate internal mutation gate after complete validation; only critical/ambiguous findings require owner review. Inspection and preview remain read-only.

A compensated result-ingestion retry now requires a new outer op_id, the same verified task/agent/result digest, strict compensated-abort state, and local-only re-ingestion. Reusing the prior committed op_id returns its cached outcome. The worker is never invoked again.


### C05 adversarial test implementation plan prepared (2026-12-03)

Added `docs/ACA2_C05_TEST_IMPLEMENTATION_PLAN_2026-12-03.md`. It maps the 41-case contract to proposed pytest modules, real-SQLite fixtures, raw-row mutation discipline, crash/multiprocess tests, existing test modules to extend, and a staged implementation order.

This is a plan only; none of the C05 adversarial tests have been implemented. DeepSeek V4.1 Flash's future task is to review this plan after the Grok source/contract review is reconciled.


### C05 independent review reconciled — contract still blocked (2026-12-03)

Grok's branch-specific review returned ACCEPT WITH CONDITIONS. Its report distinguishes confirmed source defects from potential risks that were not reproduced end-to-end. The reconciliation is recorded in `docs/ACA2_C05_GROK_REVIEW_RECONCILIATION_2026-12-03.md`.

Contract/test-plan changes on `brain-v2`:
- standalone `compensation_succeeded=true`, including historical strict booleans, is insufficient; require versioned per-owner proof bound to outer op_id, request/result digest and all touched owners;
- add full outer-operation × inner-result-envelope matrix, including outer ABORTED with missing/PREPARED inner marker and legal T29 rejected-command pairing;
- correct T08 to DUPLICATE_PREPARE for prepare-after-terminal;
- T17 now covers failure on second APPLIED finalization and explicit partial outcome;
- confirm recomputes write set inside BEGIN IMMEDIATE, validates expiry, scopes idempotency by cycle and computes post-state classification transactionally;
- ATTACH_EVIDENCE/operator acknowledgement cannot set external_outcome_status=KNOWN;
- add T31–T41 for historical booleans, key collision, reason-string spoofing, unknown event type, evidence recorded_seq mismatch, expiry, client write-set tampering, cross-cycle idempotency, lost abort marker and post-reopen scheduler reconstruction.

C05 remains design-only and **not frozen**. No runtime or C05 test code changed. Next gate: verify the revised documents for consistency, then obtain independent review of the corrected package before implementation.


### C05 review follow-up — additional source findings (2026-12-03)

The corrected contract pass was followed by a focused source read of `result_ingestion.py`, `cycle_runtime.py`, `recovery_manager.py`, `journal_integrity.py`, `journal_commit_inspector.py`, `task_orchestrator.py` and `local_event_store.py`. The source-policy audit now records:
- SRC-20: `needs_reconciliation` is derived from reason-string substring matching and controls outer operation commit eligibility; replace with explicit typed outcome.
- SRC-21: legacy RecoveryManager stores operation op_id and result task_id keys in one dictionary; separate identity namespaces are required.
- SRC-22: LocalEventStore.verify() validates hash-chain integrity but not event vocabulary/schema; hash-valid unknown events must still fail closed.

The contract's T33, T32 and T34 cover these respectively. The C05 matrix is now T01–T40. Grok's reviewed runtime/test snapshot remains `d3fb855910cfc1da80188ae08186e8c3f0504ca3`; all later changes are documentation-only. C05 remains design-only and not frozen.


### C05 follow-up review — second Grok conditions (2026-12-03)

Grok's second pass returned ACCEPT WITH CONDITIONS and identified seven remaining contract/test-plan issues. The documentation-only correction now records:
- exact proof_version=1 compensation record schema with mandatory cycle_state and scheduler owners, canonical before/after digests and revision checks;
- outer × inner matrix scoped exclusively to kind=ingest_result; non-ingest envelopes rejected, and APPLIED×COMMITTED requires strict accepted is True;
- C05 always leaves external_outcome_status=UNKNOWN;
- automatic finalization repeats the snapshot barrier under BEGIN IMMEDIATE;
- expiry uses one trusted server-side UTC timestamp; equality is expired;
- T05 has one exact oracle, T08 is exactly DUPLICATE_PREPARE;
- test ownership is mapped through T48, including canonical digest parity via LocalEventStore.request_hash and _canonical.

A normative finding-code → classification/resolution map is added in contract §9.1. The test plan remains design-only. Runtime and tests remain unchanged. C05 is not frozen pending independent re-review of this revision.


### 2026-12-03 — C05 third Grok review reconciled; contract remains unfrozen

Grok re-reviewed `brain-v2` at `3cd6ded27636e02cb909cca99dc11bb37f266cec` and returned ACCEPT WITH CONDITIONS. The reviewer confirmed six of seven prior conditions as closed and identified six additional contract gaps: self-certifying compensation proof, ATTACH_EVIDENCE escape to external KNOWN, missing cycle aggregation for IN_PROGRESS, non-ingest finalizer accepted-field handling, conflicting finding-code policy, and ambiguous expiry clock/type.

Documentation corrections now define validator-captured owner baselines in `result_commit_prepared`, validator-computed live post-compensation snapshots under owner locks and the same `BEGIN IMMEDIATE` transaction, exact digest equality and typed revision transitions; C05 `external_outcome_status` remains unconditionally UNKNOWN; cycle-level CLEAN requires every operation to be in an explicitly clean terminal state; accepted is kind-scoped; finding codes have one fail-closed default and disjoint review/refusal codes; expiry uses one SQLite UTC epoch-seconds timestamp per confirm transaction. Test plan expanded to T01–T53, including T49–T53.

No runtime or test implementation changed; no tests run for this revision. C05 remains DESIGN ONLY / NOT FROZEN pending another independent review. `main` untouched.


C05 consistency follow-up: T28 now asserts exact per-cell finding codes. `CROSS_PROTOCOL_STATE_MISMATCH` is refusal-only; incomplete but non-contradictory pairs use separate review-only codes. Removed a duplicate finding-code entry and made expiry comparison field names explicit. Documentation-only; C05 remains not frozen.


C05 final policy consistency: malformed compensation proof schema is RECOVERY_REFUSED; absent or unverifiable prepare baseline/live compensation evidence is UNRESOLVED_ABORT / REVIEW_REQUIRED. T42 now tests the exact split, and §9.1 code entries are disjoint. Documentation-only; C05 not frozen.


C05 final documentation lint: removed the obsolete secondary fallback-code label entirely from the contract and T52 wording; the sole unknown-code default is RECOVERY_REFUSED. T28 and T42 retain exact disjoint per-cell/proof-failure oracles. Documentation-only; no runtime/test changes.


C05 acceptance matrix synchronized: T27's crash-after-prepare case is now explicitly mapped in the test plan; T49–T53 are now included in both the contract matrix and plan. A document-level ID scan confirms T01–T53 are present in each. No runtime/test code changed; no tests run.


C05 T42 final parity: invalid proof schema/source/revision transition is RECOVERY_REFUSED; absent or unverifiable compensation evidence is UNRESOLVED_ABORT / REVIEW_REQUIRED. Contract and test-plan oracles aligned.


### C05 fourth independent review reconciled — not frozen

Grok re-reviewed HEAD `8e24cffb3c609056f6e46b9d0fe4488c9303cf97` and returned ACCEPT WITH CONDITIONS. The three remaining gaps are now addressed in the proposed contract/test plan:
- Compensation proof is owner-specific: CognitiveStateManager runtime revision is separate from CycleCheckpoint schema revision; cycle_state digest excludes runtime revision and validates exact update_state call receipts (delta 0 for no successful mutation, +2 for one successful forward update and one successful rollback). AgentScheduler has no revision; its full snapshot digest is checked and, if needed, restored through restore_from_snapshot then re-snapshotted. Explicit adapter mutexes covering all relevant owner mutations are a prerequisite; SQLite locking alone is not an owner lock. Durable prepare precedes owner mutation; live post-compensation snapshots and abort append share one BEGIN IMMEDIATE transaction while owner locks remain held.
- Finding-code map has one classification per code; INCOMPLETE_SCAN is separate. T28 now has one exact code per matrix cell; MISSING_NONTERMINAL_MARKER is T05-only.
- Proposal expiry is server-generated during preview from one SQLite timestamp plus SERVER_POLICY_TTL_SECONDS. Client expiry/TTL input is rejected as MALFORMED_PROPOSAL_EXPIRY; confirmation uses one SQLite timestamp and equality is stale.

T42/T49/T52/T53 and source ownership were aligned. These are docs-only changes; no runtime/test implementation changed and no tests ran. Proposed mutex/proof APIs do not exist yet. C05 remains NOT FROZEN pending independent review of lock coverage and implementability.


C05 lock-order clarification: owner mutexes are acquired first in fixed order cycle_state then scheduler; SQLite transactions are acquired afterward. No code may wait for an owner mutex while holding a SQLite transaction. This is a proposed integration invariant, not an existing runtime guarantee.


C05 scheduler proof refinement: current AgentScheduler.snapshot() omits _counter and _assignment_ids; release() can leave _counter above the highest remaining assignment ID, while restore_from_snapshot() recomputes it from remaining IDs. This can regress the allocator and reissue a released ID. The contract now requires versioned compensation_snapshot()/restore_compensation_snapshot() covering task records, exact assignment IDs, monotonic counter and max_parallel. T49 adds a release-highest-ID regression fixture; scheduler lock coverage includes dependency_ready/status because they invoke _refresh_blocked(). No runtime/tests changed.


C05 proof durability refinement: result_commit_prepared must persist full canonical before-snapshot payloads plus validator-computed digests for both owners before mutation. The abort marker stores validator-observed after-snapshot payloads plus computed digests. Reopen may verify stored proof bytes but may not generate live-owner proof from reconstructed state. T49 covers prepare/abort snapshot payload integrity; no runtime/test implementation changed.


C05 scheduler proof completeness: compensation_snapshot includes a canonical task_specs_digest (task_id, description, dependencies, required_capabilities, priority) in addition to tasks, assignment IDs, counter and max_parallel. The referenced BudgetManager must remain unchanged during ingest_result compensation; future budget mutation requires a separate owner proof. T49 covers both.


C05 source audit now records C05-SRC-24: AgentScheduler.snapshot() omits `_counter`/`_assignment_ids`, while release() preserves the monotonic counter and restore_from_snapshot() recomputes it from remaining IDs. This can regress the allocator after releasing the highest ID. The proposed full compensation snapshot and T49 regression fixture address the proof boundary; no runtime/test implementation changed.


### C05 fifth source pass — complete owner-lock closure (2026-12-03)

The owner-lock review added C05-SRC-25/26. The proposed cycle_state mutex must cover all CognitiveStateManager public mutation/read APIs, not only update_state receipts. BudgetManager is a separately mutable dependency: direct consume/refund and public mutable usage/rebindable limits bypass a scheduler-only mutex. C05 now requires a dedicated budget lock after scheduler, encapsulated immutable/defensive usage/configuration, stable budget object identity and full snapshot equality through abort append. Global order: cycle_state → scheduler → budget → SQLite. T54/T55 cover concurrent bypass and lock-order/deadlock tests. Documentation only; no runtime/test implementation; C05 remains NOT FROZEN.


### C05 nested-lock review — T56 (2026-12-03)

C05-SRC-27 records nested method calls that can self-deadlock if each API is wrapped with a plain non-reentrant Lock: scheduler ready_tasks/dependency_ready/_refresh_blocked and mutator/status paths, plus BudgetManager.consume/check. The contract now requires reentrant locks or private locked helpers, preserving cycle_state → scheduler → budget → SQLite order. T56 adds bounded-timeout tests. This is a potential implementation hazard; no runtime/test code changed.


### C05 scheduler configuration boundary — T57 (2026-12-03)

C05-SRC-28 records that AgentScheduler.max_parallel and .budget are public, directly rebindable configuration attributes. C05 now requires immutable/read-only configuration for the duration of a compensation lease or lock-aware reconfiguration unavailable during that lease. T57 verifies direct assignment/rebinding refusal, stable BudgetManager identity and task_specs_digest. Documentation only; no runtime/test source changed.


### C05 outer operation lock lease and TOCTOU boundary — T58/T59 (2026-12-03)

Source trace confirms `CycleRuntime._run()` writes outer `operation_prepared` before invoking the ingestion mutation callback, while `ingest_agent_result()` writes its inner prepare and mutates state/scheduler. C05 owner locks must therefore be acquired before `_run()` and held through inner markers, outer apply, checkpoint persistence and outer terminal marker. All preconditions must be revalidated from locked snapshots; pre-lock checks are advisory only. T58/T59 cover ordering and stale-input race refusal. Documentation only; C05 remains NOT FROZEN.


### C05 one-time budget binding compatibility — T60 (2026-12-03)

CycleRuntime currently injects its initial BudgetManager by assigning `scheduler.budget` in its constructor. C05-SRC-31 requires preserving that supported path through a one-time scheduler-lock-protected `bind_budget_once()` API, then making the reference read-only. T60 covers the constructor injection and all post-initialization rebind refusals. Documentation only; no runtime changes.


### C05 full runtime nested-lock path — T56 refinement (2026-12-03)

C05-SRC-32 records that `_run()` and `_persist_snapshot()` re-enter owner snapshot/property APIs while the outer ingestion lease is held. T56 now tests full CycleRuntime success and compensation paths under bounded timeouts, not only isolated scheduler/budget methods. Documentation only.


### C05 runtime collaborator identity — T61 (2026-12-03)

C05-SRC-33 identifies directly rebindable CycleRuntime collaborator attributes. C05 now requires read-only references and stable identity for state, scheduler, store, journal, budget, evidence, validator, agents and coordinators through the outer lease. Scheduler-only budget construction must resolve to the same canonical runtime budget object. T61 covers rebinding and construction variants. Docs only.


### C05 same-host multi-process ownership — T62 (2026-12-03)

C05-SRC-34 identifies that the planned in-memory cycle_state/scheduler/budget mutexes do not coordinate separate CycleRuntime instances in separate processes, even when they share one SQLite database. SQLite serializes writes but not in-memory owner mutation between transactions. Added a local process ownership lease before owner locks and before outer operation prepare, automatic release on process termination, and mandatory recovery before a successor runtime can mutate. Global order: process_runtime_lease → cycle_state → scheduler → budget → SQLite. T62 requires two real processes and independent SQLite connections. No runtime/test implementation changed; C05 remains NOT FROZEN pending independent review.


### C05 T62 lease lifecycle refinement (2026-12-03)

Clarified that the runtime ownership lease is acquired during CycleRuntime construction, held until explicit idempotent close()/context-manager exit, and permanently disables mutation after close. Same-process duplicate runtimes are rejected by a process-local registry; separate processes are excluded by an OS-level local lock. A successor must recover the latest durable checkpoint before mutation. T62 covers both cases and process-death release. Documentation only.
