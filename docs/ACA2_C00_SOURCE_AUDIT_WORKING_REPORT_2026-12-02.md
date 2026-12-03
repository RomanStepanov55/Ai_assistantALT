# ACA 2.0 — C00 Repository and Source Audit (working report)

Date: 2026-12-02  
Status: PARTIAL — repository inventory and first-pass static import graph completed for 84 non-test Python files; dynamic imports, remaining runtime callers, migration compatibility and executable test baseline remain open  
Audited source snapshot: `brain-v2` at `3391b41ef8fbd54214b85efe05be403ba108e052`  
Documentation branch: `brain-v2`  
No runtime source files were changed for this report.

## 1. Executive result

The repository contains a substantial ACA 2.0 foundation, including typed contracts, a cognitive state owner, a guarded lifecycle controller, a DAG scheduler, agent/coordinator registries, bounded budget accounting, evidence validation, a transactional SQLite event store, a runtime recovery protocol, and read-only reconciliation utilities.

The foundation is **not yet a fully integrated cognitive architecture**. The production-facing Alontito agent path still uses the legacy cognition/model/memory flow. The ACA2 runtime is a separate composition layer and has not been shown to own the live application request lifecycle. Several target capabilities remain absent or design-only.

Most important findings:

1. There are multiple recovery/reconciliation authorities: `CycleRuntime.recover()`, legacy `RecoveryManager.recover()`, `recovery_audit.audit_recovery_path()`, and read-only reconciliation helpers. The code and tests explicitly exercise more than one path.
2. There are two scheduler implementations with overlapping concepts: `TaskScheduler` in `brain/task_scheduler.py` and `AgentScheduler` in `brain/task_orchestrator.py`. Their APIs and persistence shapes differ.
3. `AgentDescriptor.max_concurrent_tasks` is validated but the inspected dispatch path does not enforce it. `plan_dispatch()` selects the lexicographically first enabled compatible agent and delegates only DAG/slot/budget checks to `AgentScheduler`.
4. `ContextEngine` is a deterministic, approximate token-budgeted selector; it is not yet a full provenance-preserving context pipeline and is not wired into the live answer path in the inspected application files.
5. The inspected `brain/` tree contains no dedicated Knowledge Graph implementation or Active Topic Memory implementation. These remain target requirements, not implemented modules.
6. Budget accounting still relies on caller-reported token consumption. This is documented as O7 and remains unproven at the actual model/execution boundary.
7. No CI status checks were returned for the audited documentation commit. No local Python test suite was executed in this session.

These are source observations, not claims that the whole repository has been exhaustively audited.

## 2. Repository constraints verified

Read `AGENTS.md` and `MODEL.md` on `brain-v2`.

- All work remains on `brain-v2`; `main` deploys GitHub Pages and must not be changed.
- Runtime is local-only; no cloud services or third-party runtime models.
- `own` is the answering model; `teacher` is restricted to training-example generation; `offline` must not invent a model answer.
- No Roblox/game layer may be reintroduced. `tests/test_no_roblox.py` protects this boundary.
- Runtime state/secrets and debug artifacts must not be committed.
- Generated skill code must remain inert. AST validation is not a sandbox.
- Full local test command required by repository rules: `python -m pytest tests/ -x -q`.

## 3. Source inventory — ACA2 foundation

The audited `brain/` tree contains the following source modules:

| Area | Files | Observed responsibility |
|---|---|---|
| Contracts and state | `contracts.py`, `cognitive_state_manager.py`, `cycle_controller.py` | Typed records, checkpoint schema, mutable cycle state and transition guard |
| Runtime composition | `cycle_runtime.py`, `cycle_kernel.py`, `cycle_journal_bridge.py` | Transactional cycle facade, smaller kernel seam and event-journal bridge |
| Scheduling and routing | `task_orchestrator.py`, `task_scheduler.py`, `dispatch_planner.py`, `cycle_dispatch.py`, `cycle_waves.py`, `cycle_task_flow.py`, `coordinator_registry.py`, `agent_protocol.py` | DAG task reservation, routing, agent/coordinator descriptors and wave planning |
| Evidence and results | `evidence_store.py`, `evidence_validator.py`, `result_ingestion.py`, `result_commit_inspector.py`, `journal_commit_inspector.py` | Evidence lifecycle, claim-reference checks, result ingestion and commit inspection |
| Persistence and recovery | `local_event_store.py`, `journal_integrity.py`, `runtime_events.py`, `recovery_protocol.py`, `recovery_manager.py`, `runtime_reconciliation.py`, `recovery_audit.py`, `reconciliation_planner.py`, `cycle_reconciliation.py`, `cycle_consistency.py`, `cycle_integrity_audit.py` | SQLite event/checkpoint store, hash/integrity validation, recovery and read-only diagnostics |
| Completion and verification | `completion_manager.py`, `completion_entry.py`, `verification_entry.py`, `cycle_verification.py`, `execution_barrier.py`, `reflection_entry.py` | Criteria-based completion, execution barrier, verification and reflection entry |
| Budgets and invariants | `budget_manager.py`, `resource_governor.py`, `runtime_invariants.py` | Bounded counters, pacing and cross-owner invariants |
| Cognition, context and learning | `cognition.py`, `context_engine.py`, `learning_engine.py`, `autonomy.py`, `consolidation.py`, `experience_memory.py`, `task_planner.py`, `neuro_lab.py`, `opus_local_core.py`, `skill_synthesis.py` | Legacy cognition scaffold, context selection, learning records, autonomy and supporting tools |
| Other | `voice_chat.py`, `__init__.py` | Voice interface and package entry |

The repository also contains the live application package under `alontito/`, including `agent.py`, `brain.py`, `memory.py`, `model.py`, `selfdev.py` and the desktop/web companion code. The live agent, app initialization, memory, experience store and model gateway were inspected selectively; the full application caller graph is not yet complete.


## 3A. Live application composition and persistence boundaries

The inspected production entry path is:

`alontito.py` → `alontito.app.main` → `App.__init__()` → `Memory`, legacy `Brain`, `Agent`, and `AlontitoMCPServer`.

Within `Agent`:
- `answer()` handles explicit skills first, otherwise calls the lazy `brain.cognition.CognitiveCore`.
- `CognitiveCore` receives `Agent._brain_chat`, which routes to `ModelGateway.chat(role="own")`.
- Recall uses legacy `Memory` facts and `brain.experience_memory.ExperienceMemory`.
- `_after_answer()` stores own-model exchanges as unapproved learning examples and experience records; the learning export path is approval-gated.
- `autonomy_tick()` lazily calls `brain.autonomy.AutonomyEngine`.
- No ACA2 `CycleRuntime`, `CognitiveStateManager`, `AgentScheduler`, `ContextEngine`, or ACA2 recovery service is constructed by the inspected application initialization path.

This confirms a key integration gap: ACA2 has its own typed cycle runtime and task pipeline, but the live app's main answer lifecycle still runs through the legacy cognitive core and legacy stores.

### Current persistence stores observed

| Store | Default path / mechanism | Notes |
|---|---|---|
| Legacy user memory | `data/alontito/memory.json` | Atomic temp-file replacement; stores facts, skills, questions and runs |
| Legacy journal | `data/alontito/journal.jsonl` | Append-only JSONL events; no shared schema registry observed |
| Experience memory | `data/alontito_memory.sqlite3` | Creates `visual_states` and `experiences` tables in its constructor |
| Learning engine | `data/alontito_learning.sqlite3` plus `data/curated_training.jsonl` | Creates learning/evaluation/promotion tables in its constructor; approved examples exported to JSONL |
| ACA2 event store | Caller-supplied SQLite path | Creates events/checkpoints/operations/runtime_checkpoints/evidence_records; adds `generation` with an in-place ALTER TABLE if missing |

No single repository-wide schema-version/migration registry was identified in the inspected store implementations. The current schema evolution is distributed across store constructors and one local ALTER TABLE. This must be reconciled before the legacy and ACA2 stores are unified or migrated.


## 3B. Exact source-tree and caller evidence (second pass)

The recursive tree for the audited branch snapshot contains 270 archive entries (including repository metadata and assets). The Python architecture is distributed across `brain/`, `alontito/`, the root entrypoints and `tests/`. No `.github/workflows/` directory appears in the returned tree; therefore this branch snapshot does not expose a repository-owned GitHub Actions test workflow.

### Recovery caller references found in inspected source

- `brain/recovery_audit.py` imports and instantiates `RecoveryManager` as its default candidate-reconstruction engine.
- `tests/test_recovery_manager.py` tests the legacy replay API directly.
- `tests/test_recovery_audit.py` tests the audit composition, including injection of a fake recovery manager.
- `tests/test_cycle_runtime.py` exercises both `CycleRuntime.recover()` and `RecoveryManager.recover()` in separate scenarios.
- The inspected live app construction and `Agent` request path do not instantiate either recovery service.
- A first-pass static import graph was extracted for all 84 non-test Python files. Conditional imports, importlib/runtime-loaded modules and dynamically selected entrypoints still require targeted caller tracing; the graph is not runtime proof. The references above are confirmed callsites, not a proof that no other callsite exists.

### Scheduler contract comparison

`TaskScheduler` and `AgentScheduler` are not just two names for the same class:
- `TaskScheduler` is constructed with an initial task collection and exposes status through its own state mapping; its assignment API selects a ready task from supplied capabilities.
- `AgentScheduler` accepts tasks incrementally, returns explicit `Assignment` records, supports snapshots/restoration, and is embedded in `CycleRuntime`.
- Both implement dependency-DAG checks, bounded slots, capability matching and optional budget consumption. The newer scheduler is the one used by `CycleRuntime` and `dispatch_planner`; the older scheduler is separately tested and documented.
- No compatibility adapter or explicit deprecation marker was found in the inspected modules. Do not delete the older scheduler until its external consumers and compatibility obligations are traced.

### Per-agent concurrency finding — strengthened

`AgentDescriptor.max_concurrent_tasks` is validated as a positive integer. However, `plan_dispatch()` sorts eligible descriptors by `agent_id`, chooses the first candidate, and calls `AgentScheduler.assign()`. The scheduler enforces a global `max_parallel` count over active assignments, not a per-agent active-assignment count. Thus the descriptor's per-agent concurrency field is currently descriptive rather than enforced in this dispatch path. Existing `tests/test_dispatch_planner.py` do not cover per-agent concurrency limits.

### Storage schema/version findings

| Store | Schema/version evidence | Migration concern |
|---|---|---|
| `alontito/memory.py` | JSON object has `VERSION = 1`; load merges the decoded object into defaults and only backfills a small number of keys | No explicit version migration chain or strict validation of older/newer payloads was observed |
| `brain/local_event_store.py` | Creates `events`, `checkpoints`, `operations`, `runtime_checkpoints`, `evidence_records`; adds `runtime_checkpoints.generation` with `ALTER TABLE` if missing | Schema evolution is embedded in store initialization; no central migration registry |
| `brain/experience_memory.py` | Creates `visual_states` and `experiences`, with two indexes | No schema version table/migration registry observed |
| `brain/learning_engine.py` | Creates `learning_examples`, `eval_runs`, `promotions`, with an approval/export index | No schema version table/migration registry observed |

The user-data stores are separate. No migration/import path from legacy JSON memory or JSONL journal into ACA2 checkpoints/events was identified in the inspected code. Do not merge or rewrite these stores as part of C00.

## 3C. CI and test baseline

- The recursive branch tree did not return a `.github/workflows/` directory.
- GitHub commit status for the previously audited commit returned no status checks.
- No successful CI run is therefore available as a reproducible baseline from the inspected branch metadata.
- Local execution is not yet established. Historical docs explicitly state that some foundations' tests were authored but not executed in their original environment.
- A baseline must be run in a real Python environment with the repository's declared requirements and the repository-prescribed command `python -m pytest tests/ -x -q`. Do not infer a passing baseline from the presence of test files.


## 3D. Documentation/source drift corrected during C00

Two concrete contradictions were verified and corrected on `brain-v2`:

1. `MODEL.md` stated that `roblox_watch_back` had been removed with the game layer but still listed it as an active animation. The stale animation entry was removed and the remaining numbered list was renumbered.
2. `MODEL.md` described skill synthesis as an active AST → smoke-test → registry pipeline, while `brain/skill_synthesis.py` explicitly refuses synthesis and loading because AST is not a sandbox. The model specification now accurately states that synthesis, execution and registration are disabled until real isolation exists. The misleading `SkillSynthesizer.synthesize()` method docstring was corrected to match its actual fail-closed behavior; runtime behavior was not changed.

These are documentation-accuracy corrections only. No generated code execution, auto-registration, game functionality or runtime behavior was enabled.


## 3E. Production entrypoint clarification

The application has two inspected launch surfaces, both still outside ACA2 Runtime:

1. Terminal path: `alontito.py` imports `alontito.app.main`; `App.__init__()` constructs legacy `Memory`, `Brain`, `Agent` and MCP server.
2. Desktop/web companion path: `alontito_launcher.py` starts `pult/server.py`; the server's `AgentBinding.bind()` lazily constructs `alontito.agent.Agent`, and `AgentBinding.ask()` delegates to `Agent.answer()`.

The production `Agent.answer()` path handles explicit built-in skills first, otherwise uses `Agent._cognition()` to construct the legacy `brain.cognition.CognitiveCore`, which is wired to `ModelGateway` with role `own`. On `ModelUnavailable`, it returns the explicit offline response. `Agent._after_answer()` stores own-model exchanges as unapproved learning examples and experience records.

The `alontito.brain.Brain` class is a separate legacy reflection/summary helper; its own `propose()` returns `None` by design. It is not the ACA2 cognitive-state owner. The Pult background thread calls the legacy `Agent.autonomy_tick()` on its minute cadence. None of these inspected production paths constructs the ACA2 cycle kernel/runtime, typed state manager, scheduler, context engine or recovery service.

This confirms the migration must be an adapter-based, staged replacement of the actual request path, not a rename or direct substitution of `alontito.brain.Brain`.

## 4. Implementation status matrix

| Capability | Status | Evidence / limitation |
|---|---|---|
| Typed cycle/evidence/agent contracts | PARTIAL | `contracts.py` provides typed dataclasses and version-1 checkpoint validation; integration with all legacy data formats is not established |
| Single mutable cognitive-state owner | PARTIAL | `CognitiveStateManager` exists and uses defensive snapshots/revisions; its own module documentation says it is not wired into the legacy runtime |
| Lifecycle transition guard | PARTIAL | `CycleController` exists; `CycleKernel` and `CycleRuntime` are separate compositions |
| Transactional cycle runtime | IMPLEMENTED AS A FOUNDATION | `CycleRuntime` wraps owner mutations in prepare/apply/checkpoint/commit and uses generation-based checkpoint writes; application-level integration is not established |
| Durable evidence and journal integrity | IMPLEMENTED AS A FOUNDATION | `LocalEventStore`, `EvidenceStore`, `journal_integrity.py`; Mission 4 records tests run by its author, not independently re-run here |
| Conservative runtime recovery | IMPLEMENTED AS A FOUNDATION | `CycleRuntime.recover()` has ordered protocol and refuses untrusted durable state; still coexists with legacy recovery |
| Operator reconciliation | DESIGN_ONLY / PARTIAL DIAGNOSTICS | Mission 5 design exists; read-only planners/audits exist; no preview/confirm mutation API exists |
| DAG task scheduling | PARTIAL | `AgentScheduler` is bounded and deterministic; a second `TaskScheduler` exists; neither proves autonomous worker execution |
| Multi-agent routing | PARTIAL | Registries and dispatch reservation exist; no agent execution engine is provided by the inspected modules |
| Per-agent concurrency policy | UNVERIFIED / APPARENT GAP | `max_concurrent_tasks` exists on descriptors but is not checked in `plan_dispatch()` |
| Claim-to-evidence validation | PARTIAL | Reference/status validation exists; it does not assess semantic truth |
| Context selection | PARTIAL | Simple lexical ranking and approximate chars/4 token estimates; no active-topic lifecycle or complete retrieval/compression/restoration pipeline |
| Layered memory | PARTIAL / NOT ESTABLISHED | Existing legacy memory and experience store exist; a complete working/episodic/semantic/procedural/self memory integration is not present in the inspected tree |
| Knowledge Graph and Explorer | ABSENT IN INSPECTED TREE | No dedicated graph store/API/explorer module found in the `brain/` inventory |
| Iterative understanding / 9-stage reasoning | PARTIAL | `cognition.py` has effort routing, decomposition, plan/draft/critique and grounding; this is not the full target pipeline |
| Controlled learning / promotion | PARTIAL | `learning_engine.py` stores/exports approved examples and records score-based promotions; it cannot itself prove the candidate and baseline were evaluated on the same held-out suite |
| Multimodal evidence engine | NOT ESTABLISHED | Existing voice/visual companion code is not proof of typed perception observations integrated into ACA2 |
| Safe skill synthesis | BLOCKED BY DESIGN | `skill_synthesis.py` refuses unsafe execution; preserve this refusal until real isolation exists |
| Own local model boundary | IMPLEMENTED IN LEGACY GATEWAY | `alontito/model.py` separates own/teacher/offline and rejects non-local own endpoints; ACA2 runtime-to-model adapter is not yet established |

## 5. Recovery and reconciliation authority map

### 5.1 `CycleRuntime.recover()`

- Reads and verifies the global event chain and the runtime checkpoint.
- Checks operation rows against journal markers via `verify_operation_journal()`.
- Classifies COMMITTED / ABORTED / PREPARED / APPLIED operations.
- Reconstructs state, scheduler, evidence and budget from the checkpoint.
- Runs invariant and reconciliation checks.
- May append a COMMITTED marker for an APPLIED operation only when the operation is already durably represented and no findings remain. This is bookkeeping finalization, not external-work replay.
- Does not invoke the scheduler's workers or repeat external actions.

### 5.2 Legacy `RecoveryManager.recover(store, cycle_id)`

- Uses the legacy `checkpoints` table via `load_checkpoint()`, not the runtime-checkpoint API.
- Replays an allowlist of state events after the legacy checkpoint.
- Treats operation/result envelope events and evidence markers as markers, not state deltas.
- Returns open-operation and reconciliation information.
- Does not mutate stores or execute external work.
- Remains a separate recovery implementation with different reconstruction semantics.

### 5.3 `audit_recovery_path()`

- Calls `RecoveryManager` by default.
- Combines the replay candidate with cycle integrity, reconciliation planning and result-commit inspection.
- Is read-only and refuses readiness when any audit finding exists.
- It is not the same protocol as `CycleRuntime.recover()`.

### 5.4 Read-only diagnostics

- `runtime_reconciliation.reconcile()` checks runtime checkpoint, owners, evidence, budget, lifecycle, scheduler and operations.
- `cycle_reconciliation.reconcile_cycle_snapshot()` composes cycle/scheduler consistency and a conservative plan.
- `recovery_audit.audit_recovery_path()` is a separate aggregate diagnostic.
- No operator preview/confirm API was found in the inspected source.

### 5.5 Caller findings (partial)

- `tests/test_cycle_runtime.py` directly exercises `CycleRuntime.recover()` and also calls `RecoveryManager.recover()`.
- `tests/test_recovery_manager.py` directly exercises legacy event replay.
- `brain/recovery_audit.py` constructs `RecoveryManager` by default.
- The inspected `alontito/agent.py`, `alontito/brain.py` and `alontito.py` excerpts did not show a production caller of either ACA2 recovery API. This is not yet a repository-wide proof of no callers; exhaustive import/caller tracing remains open.

**Conclusion:** the Mission 5 design's concern about split recovery authorities is confirmed by source. Do not implement the mutating operator API until all callers, durable formats and trust assumptions are mapped and one canonical recovery contract is selected.

## 6. Concrete issues for follow-up

### C01 — ownership and duplicate contract audit

- Compare `TaskScheduler` and `AgentScheduler`; establish whether the former is legacy, unused, or required for compatibility.
- Compare `CycleKernel` and `CycleRuntime` ownership boundaries; avoid allowing both to mutate the same live cycle.
- Trace legacy `alontito.agent` cognition/memory/model path against the ACA2 typed runtime.
- Establish one canonical contract for task, assignment, result, lifecycle, checkpoint and evidence records.

### C05 — recovery unification

- Map every recovery call site and the exact database tables each path reads/writes.
- Compare legacy event replay against runtime checkpoint reconstruction, including events that can occur after each checkpoint.
- Define one finding vocabulary and policy matrix.
- Preserve explicit version adapters for historical records.
- Add tests proving legacy callers delegate to or safely adapt into one canonical validator.
- Do not add a generic state setter or arbitrary SQL repair endpoint.

### Additional targeted follow-ups

- Enforce or remove the currently unenforced `AgentDescriptor.max_concurrent_tasks` contract.
- Add token accounting at the actual model/execution boundary (O7).
- Decide whether the approximate context token estimator is acceptable for the first integration or requires a tokenizer adapter.
- Design Active Topic Memory and Knowledge Graph as explicit modules with provenance before claiming either feature exists.
- Validate `LearningEngine.compare_and_promote()` inputs against a recorded evaluation protocol rather than trusting free-form scores alone.

## 7. Test inventory and verification status

The tree contains dedicated tests for the core contracts and runtime, including:

- `test_contracts.py`, `test_cognitive_state_manager.py`, `test_cycle_controller.py`, `test_cycle_kernel.py`
- `test_agent_protocol.py`, `test_coordinator_registry.py`, `test_task_scheduler.py`, `test_task_orchestrator.py`, `test_dispatch_planner.py`, `test_cycle_dispatch.py`, `test_cycle_task_flow.py`
- `test_evidence_store.py`, `test_evidence_validator.py`, `test_result_ingestion.py`, `test_result_ingestion_compensation.py`, `test_result_ingestion_journal.py`
- `test_local_event_store.py`, `test_journal_commit_inspector.py`, `test_recovery_manager.py`, `test_recovery_audit.py`, `test_runtime_reconciliation.py`, `test_runtime_durability.py`, `test_runtime_multiprocess.py`, `test_runtime_faults.py`, `test_runtime_adversarial.py`, `test_runtime_model_sequences.py`, `test_runtime_recovery_stress.py`, `test_runtime_wave_faults.py`
- `test_context_engine.py`, `test_autonomy.py`, `test_consolidation.py`, `test_learning_engine.py`, `test_selfdev.py`, `test_skill_synthesis.py`
- legacy application and safety tests including `test_agent.py`, `test_model.py`, `test_no_roblox.py`, `test_alontito.py`, `test_pult.py`, `test_pet_logic.py` and voice/automation tests.

The full tree inventory also contains helper subprocess files: `runtime_cas_child.py`, `runtime_crash_child.py`, and `runtime_harness.py`.

Verification performed in this audit:
- GitHub branch files were fetched and read.
- The exact tree for the audited commit was inspected.
- Commit status API returned no status checks for `7eda0639...`.
- No Python interpreter or local checkout was used; no tests were executed in this session.

The Mission 4 document records 670 passing tests from its own worktree run. That result is historical agent-reported evidence and has not been independently re-run in this audit.

## 8. Next gate

C00 remains **PARTIAL** until:
1. the full `brain/` and `tests/` inventory is cross-referenced to all imports/callers;
2. application entrypoints and runtime composition are mapped end-to-end;
3. SQLite schemas, migrations and legacy serialization formats are compared;
4. every recovery path and its callers are accounted for;
5. the findings are reconciled with the pre-repository design history and user requirements.

After that, C05 can move from design to a narrowly scoped implementation plan. No runtime source change is authorized by this report.

## 9. Second-pass audit limitations

The exact recursive tree and the relevant source/test files were read through the GitHub connector. A separate isolated browser environment could download the public branch archive, but its execution session did not persist across calls; no test command was run from that archive. The source report therefore remains an evidence-backed working audit, not a complete automated static-analysis report. The import graph and migration coverage must remain open until all Python source references are enumerated and validated.

## 3F. First-pass complete Python source/import inventory

The recursive brain-v2 tree at 3391b41ef8fbd54214b85efe05be403ba108e052 contains **157 Python files**: 84 non-test Python files and 73 test/support files under tests/. The non-test inventory includes 51 files under brain/ and 16 under alontito/. A first-pass static import extraction was completed across all 84 non-test files, including the root entrypoints, Pult server, evaluation, training and tool entrypoints. Package __init__.py files were included; optional platform/voice imports were checked separately.

### Confirmed internal dependency edges

- Root terminal entrypoint: alontito.py → alontito.app.
- Legacy application: alontito.app → alontito.agent; alontito.agent → brain.cognition, brain.autonomy, brain.learning_engine, brain.experience_memory, and brain.skill_synthesis (lazy/conditional imports in the agent implementation).
- Desktop/web: alontito_launcher.py → pult/server.py → alontito.agent; Pult also loads legacy model, automation, inbox, PC-action and desktop-pet modules.
- ACA2 runtime: brain.cycle_runtime composes contracts/state, dispatch, journal, evidence, verification, reconciliation, recovery protocol and task orchestration modules.
- Evaluation/training entrypoints: evaluation.compare_models → brain.learning_engine + evaluation.regression_suite; tools.teacher_generate → alontito.model + brain.learning_engine; training.self_train_lora → brain.learning_engine.
- Cross-layer dependencies remain: brain.autonomy → alontito.selfdev and brain.consolidation → alontito.memory. Conversely, legacy alontito.agent imports ACA2-adjacent brain modules. This is real package coupling; do not assume the brain/ package is a self-contained replacement boundary.
- brain.opus_local_core imports ExperienceMemory, LearningEngine and skill_synthesis; the static pass did not establish it as part of the production request path.

This is a static source-import inventory. It does not prove which conditional imports execute in each runtime mode, and it does not yet enumerate every attribute-level caller or plugin/dynamic loader. The 73 test/support files were inventoried separately; no test command was executed in this pass.

## 3G. Additional persistence compatibility and reliability risks

1. **Legacy JSON version is declared but not enforced.** alontito.memory.Memory.VERSION = 1; load() merges any decoded dictionary into defaults and backfills only skills and facts. It does not reject a newer version, validate a supported version range, or execute a versioned migration chain. A payload with an unexpected schema can therefore be accepted as if compatible. This is a source-level compatibility risk; no data was modified.
2. **Relative SQLite paths depend on process working directory.** ExperienceMemory defaults to data/alontito_memory.sqlite3; LearningEngine defaults to data/alontito_learning.sqlite3 and data/curated_training.jsonl. These paths are relative to the process working directory, whereas legacy Memory derives its default path from the repository root. The standard .bat launchers change to their own directory and alontito_launcher.py starts Pult with cwd=ROOT, so the supported launch paths anchor the working directory to the repository. Direct invocation of the Python entrypoint from an arbitrary working directory can still select a different database. This is a robustness risk, not a confirmed defect in the standard launch flow.
3. **Approved-example export has a cross-store crash window.** LearningEngine.export_approved() appends JSONL records and then marks their SQLite rows exported within the SQLite connection context. The filesystem append and SQLite transaction are not atomic together. A process failure after the append but before the database commit can leave the rows pending and cause a retry to append duplicate JSONL records. The inspected tests cover approval gating and ordinary repeat export, but no crash injection at this boundary was found. This is a source-level risk, not a reproduced failure.
4. **Schema ownership remains distributed.** LocalEventStore performs one additive generation column migration; ExperienceMemory and LearningEngine create tables/indexes without a visible schema-version registry. Legacy JSON memory uses its own version field without a migration dispatcher. No migration/import path from the legacy JSON/JSONL stores into ACA2 durable state was identified in the inspected source.

## 3H. C00 remaining closure conditions

- Trace conditional imports and attribute-level callers for the legacy/new cross-layer modules; verify whether any dynamic module loading reaches ACA2 runtime or persistence.
- Inspect all remaining recovery-related test fixtures and legacy/ACA2 data serialization contracts, including checkpoint versions and operation/evidence payload evolution.
- Establish actual launch working directories for terminal and Pult paths before changing any default data paths.
- Decide how exactly-once or deduplicated JSONL export should be guaranteed across the SQLite/filesystem boundary; do not patch without a transaction/idempotency design and regression test.
- Obtain a reproducible Python environment for python -m pytest tests/ -x -q; no test result is claimed here.
- Keep C00 PARTIAL until the above checks are closed or explicitly accepted as deferred risks. Mission 5 mutating reconciliation remains blocked on C00 and the separate C05 policy audit.

## 3I. Dynamic-loader and external-caller pass

- Inspected dynamic-loading references in omni_link.py, skill_synthesis.py, opus_local_core.py, desktop_pet.py, pet_terminal.py and voice_chat.py.
- SkillSynthesizer._load_existing() is a no-op, _load_file() returns False, and synthesize() refuses to draft/write/load/register generated code. OpusLocalCore.create_and_register_tool() refuses; its _load_tool_file() returns False and _load_existing_tools() is a no-op. No active generated-Python execution path was found in these loaders. Preserve this fail-closed behavior.
- omni_link.missing_packages() uses importlib.util.find_spec() to detect optional packages; it does not dynamically import or execute them. desktop_pet starts its own desktop-pet child process through an explicit script path; this is not the generated-tool loader.
- A cross-file symbol-reference pass over all 84 non-test Python files found no external production caller/constructor for CycleRuntime, OpusLocalCore, NeuroLab or VoiceInterface. CycleRuntime is composed internally by ACA2 modules and exercised in tests, but no production Agent/App/Pult wiring was found. OpusLocalCore, NeuroLab and VoiceInterface remain standalone/optional subsystems in the inspected source snapshot.
- Checkpoint contract serialization is explicitly revisioned: CONTRACT_VERSION=1 and CycleCheckpoint rejects any other revision. RecoveryManager rehydrates through CycleCheckpoint.from_dict(), so unsupported checkpoint revisions fail closed. However, the nested checkpoint state and event payload dictionaries remain open-ended, and the journal event envelope has no separate event-schema version/migration registry. No version-to-version migration dispatcher was found.
- Launch-path correction: Alontito.bat, Alontito_Terminal.bat and Pult.bat change to the script directory; alontito_launcher.py launches Pult with cwd=ROOT. Thus CWD-relative LearningEngine/ExperienceMemory paths are stable in the standard launchers, while arbitrary direct invocation from another working directory remains a possible split-store condition.
- No runtime source was changed and no tests were run. These are source-level findings from the branch snapshot, not runtime verification.


## 3J. Checkpoint/evidence serialization and test-tooling contract

- CycleCheckpoint serialization is explicitly revisioned: contracts.py defines CONTRACT_VERSION=1, CycleCheckpoint.__post_init__ rejects any other checkpoint revision, and from_dict constructs through that validator. Both legacy RecoveryManager replay and CycleRuntime.recover() therefore reject malformed/unsupported checkpoint revisions instead of silently interpreting them.
- EvidenceRecord validates the EvidenceStatus enum and timestamps; EvidenceStore.from_snapshot checks identity-key consistency. Durable evidence rows are checksummed, and LocalEventStore journals first writes/status/provenance updates transactionally with the runtime checkpoint bundle. These are positive foundations; they do not supply a migration dispatcher for future schema changes.
- The nested checkpoint state, runtime extras, evidence metadata and general event payload remain dictionaries with module-specific validation. The journal event envelope has no explicit schema-version field or versioned migration registry. Adding/removing fields in these payloads therefore requires deliberate compatibility tests and migration policy before deployment.
- Test tooling remains under-specified: requirements.txt lists runtime dependencies and requirements-training.txt lists optional training dependencies, but neither declares pytest and no requirements-dev.txt/pyproject.toml/test dependency manifest was found in the tree. The repository's prescribed command uses pytest, and tests import pytest. This is a reproducibility gap, not evidence that tests fail.
- No tests were run. C00 remains PARTIAL until the test environment/dependency contract is reproducible and the remaining recovery/persistence compatibility checks are closed or explicitly deferred.

## 3K. Result-ingestion compensation marker is not interpreted conservatively by legacy recovery

### Source trace

- `brain/result_ingestion.py` writes `result_commit_prepared` before changing the cycle receipt and scheduler.
- If scheduler completion fails, the code attempts to restore the prior cycle receipt/dispatch state. It then writes `result_commit_aborted` with `compensation_succeeded` derived from whether that rollback succeeded.
- When rollback fails, the marker explicitly carries `compensation_succeeded=False`, and the returned reason says integrity review is required. `CycleRuntime.ingest_result()` propagates that into its operation result's `needs_reconciliation` flag; its `commit_if` gate leaves the outer operation APPLIED rather than COMMITTED.
- However, `RecoveryManager.recover()` currently handles every `result_commit_aborted` identically: it removes the task from `open_operations` without inspecting `compensation_succeeded`. The old recovery candidate can therefore report no open result-commit operation even when the receipt rollback explicitly failed.
- `journal_integrity._envelope_issues()` and `journal_commit_inspector.inspect_journal_result_commits()` validate prepare/terminal marker sequencing, but do not validate the compensation outcome. They can classify a failed-compensation abort marker as a syntactically closed sequence.
- `recovery_audit.audit_recovery_path()` constructs `RecoveryManager()` by default. Its state/scheduler integrity checks often catch the remaining divergence, but the recovery candidate and commit-sequence audit themselves discard the explicit failure signal. A future caller must not interpret a closed marker sequence as proof that compensation succeeded.

### Test coverage gap and required disposition

- Correction after inspecting the full recovery-related test inventory: `tests/test_result_ingestion_compensation.py::test_compensation_failure_is_explicit` DOES inject scheduler.finish() failure plus receipt rollback failure and verifies that the surviving result receipt and `compensation_succeeded=False` outcome are explicit. The gap is downstream interpretation, not failure injection at the ingestion boundary.
- `tests/test_recovery_manager.py` does not feed that failed-compensation journal into RecoveryManager or assert that it remains unresolved. `tests/test_journal_commit_inspector.py` tests a normal committed terminal marker and terminal-without-prepare, but not aborted markers with false/missing/malformed compensation outcome. `tests/test_recovery_audit.py` has no failed-compensation scenario.
- The current `recovery_audit` composition also runs state/scheduler integrity checks; in the existing compensation-failure fixture those checks should detect the surviving receipt paired with a RUNNING scheduler task. Therefore this finding does NOT establish that the composed audit reports the whole incident as clean. It establishes that the recovery candidate and journal-sequence inspector discard a safety-relevant field, weakening the completeness and consistency of the unified finding set.
- Required fail-closed behavior: `compensation_succeeded` must be a strict boolean for `result_commit_aborted`; false, missing or malformed values must remain an unresolved reconciliation finding in every recovery/audit path. Do not remove the prepare from the unresolved set as if compensation were confirmed. Add downstream recovery/inspector/audit tests for false/missing/malformed values, including an otherwise structurally matching state/scheduler snapshot.
- This is a confirmed source-level policy defect in the legacy recovery interpretation, not a reproduced end-to-end exploit or proof that CycleRuntime bypasses its guards. Do not patch during C00; carry it into the C05 recovery-authority/policy audit and require regression tests before unifying recovery.

## 3L. Revised C00 closure checklist

- Add explicit failed-compensation semantics and adversarial tests to the C05 recovery-policy audit; keep legacy recovery audit from declaring a clean result solely from a terminal abort marker.
- Complete remaining recovery/caller and serialization compatibility review.
- Establish a reproducible test dependency/environment contract and run the prescribed test suite in a real environment before claiming a baseline.
- C00 remains PARTIAL. No runtime source was changed and no tests were executed in this pass.

## 3M. Test discovery defect in LocalEventStore tests

`tests/test_local_event_store.py` contains `if __name__ == "__main__": unittest.main()` before two further indented methods: `test_event_cursor_global_and_cycle_scoped` and `test_event_cursor_validation`. Those method definitions are inside the `if` suite, not inside `TestLocalEventStore` at class scope. Under normal pytest import (`__name__` is the module name), the guarded suite is skipped and those two tests are never defined/discovered. Running the file directly invokes `unittest.main()` before reaching them, so they are not reliably run in that mode either. A static scan of all 73 Python files under `tests/` found no other test methods defined under a module-level `__main__` guard. Move both methods into `TestLocalEventStore` before the main guard (or into top-level pytest functions after the class), then verify pytest collection explicitly. This is a confirmed test-discovery defect from source inspection; no test command was run and no test was changed in this audit.

This finding reinforces the test-baseline limitation: authored tests are not necessarily collected merely because they exist in the file tree. C00 remains PARTIAL until collection and execution are demonstrated in a reproducible environment.


## 3N. Recovery protocol can emit duplicate `decide` steps

`brain/recovery_protocol.py` documents that each protocol step name is emitted exactly once by a completed recovery call, and `STEPS` contains one `decide` slot. In `CycleRuntime.recover()`, however, the `for op in finalize` loop appends `step("decide", FINALIZED, ...)` for every APPLIED operation it successfully finalizes. If more than one finalization candidate is present, `report.protocol` contains multiple `decide` entries; `recovery_protocol.ordered()` sorts but does not deduplicate them. The protocol shape then violates its own declared contract, even though the aggregate classification may still be correct.

Current tests assert the exact nine-step sequence for a clean recovery and test a single finalized operation, but no multi-finalization candidate case was found. Required correction: collect finalized operation IDs during the loop and emit one `decide` step after all candidates, with an aggregate detail/verdict; ensure the final decision step reflects any failed finalization. Add a test with at least two safe APPLIED candidates and assert each name in `recovery_protocol.STEPS` appears exactly once. This is a source-level contract defect; no runtime code or tests were changed and no tests were run in this audit.


## 3O. Checkpoint schema revision accepts a boolean value

`CycleCheckpoint.__post_init__()` currently checks `self.revision != CONTRACT_VERSION` without first requiring an integer that is not a boolean. In Python, `True == 1`, so `CycleCheckpoint.from_dict()` accepts `{"revision": true, ...}` as schema revision 1. The top-level runtime operation revision has an explicit bool rejection in `CycleRuntime.recover()`, but the checkpoint's own schema revision does not. This weakens strict schema-version validation and makes malformed serialized data appear supported. Require `isinstance(revision, int) and not isinstance(revision, bool)` before comparing with `CONTRACT_VERSION`; add a contract test and recovery test for boolean revision. No code or tests were changed in this audit.

## 3P. Malformed dispatch field types can escape structured recovery reporting

`CycleRuntime._validate_snapshot()` validates task-spec identities as strings, but the dispatch loop reads `task_id` and `status` and uses them in set membership (`task_id not in spec_ids`, `status not in valid_statuses`) before checking that they are hashable values of the expected types. A list/dict in either field can raise `TypeError`. `CycleRuntime.recover()` calls `_validate_snapshot()` outside a protective exception boundary, after scheduler reconstruction has already recorded any scheduler reconstruction error. Thus a malformed but checksum-consistent checkpoint can cause `recover()` itself to raise instead of returning a typed `RuntimeRecoveryReport` with a refusal/manual-review finding. No external work is replayed, but the report contract is not robust against malformed serialized state.

Required behavior: validate dispatch `task_id`, `assignment_id`, `agent_id` and `status` types before set/dict membership or indexing; convert any unexpected validation exception into a fail-closed finding while preserving the original exception class for diagnostics. Add adversarial tests for list/dict/null values in these fields and assert recovery returns a non-clean report rather than escaping. No code or tests were changed in this audit.


## 3F. Result-commit abort semantics — cross-inspector disagreement

A focused read of `brain/result_ingestion.py`, `brain/recovery_manager.py`, `brain/journal_integrity.py`, and `brain/journal_commit_inspector.py` found two related recovery-contract defects:

1. **Abort compensation outcome is discarded downstream.** `ingest_agent_result()` emits `result_commit_aborted` with `compensation_succeeded=True` when receipt rollback succeeds and `False` when it fails. Legacy `RecoveryManager` closes every abort marker without inspecting this field. Both journal inspectors validate marker shape/order but do not require a strict `True` compensation outcome. Thus the journal-sequence layer can classify a structurally closed abort without surfacing the failed/unknown compensation result. This does not prove the full composed audit is otherwise clean: state/scheduler integrity checks can independently identify the surviving receipt mismatch.
2. **The two journal inspectors disagree about retry-after-abort.** `journal_integrity._envelope_issues()` explicitly allows a new prepare after an abort (while rejecting another prepare while one is active and any prepare after a successful commit). `journal_commit_inspector.inspect_journal_result_commits()` instead keeps every terminal task in a `terminal` set and rejects any later prepare, including after an abort. A successful receipt compensation leaves the task receipt absent and permits the caller to retry the still-active task, so prepare → abort(compensation true) → prepare is a supported sequence at the ingestion boundary but is reported as `DUPLICATE_PREPARE` by the standalone inspector.

Existing `tests/test_journal_commit_inspector.py` covers pending, one committed terminal, and terminal-without-prepare only; it does not cover abort/retry or compensation flag semantics. Existing `tests/test_result_ingestion_compensation.py` does cover both successful and failed receipt compensation at the ingestion boundary. Downstream tests are missing.

**Required contract before C05 implementation:** define one shared result-commit transition validator and use it in both inspectors and recovery classification. It must (a) permit retry only after an abort with `compensation_succeeded is True` exactly, (b) keep false/missing/malformed compensation unresolved and blocking clean classification, (c) reject retry after commit, and (d) preserve the distinction between bookkeeping completion and external execution truth. Add cross-inspector parity tests and recovery-audit composition tests. No runtime source or tests were changed in this audit pass.


## 3G. Malformed result status is coerced into a valid failure outcome

Two independent read-only integrity paths use the same permissive conversion:

- `CycleRuntime._validate_snapshot()` computes receipt success as `str(receipt.get("status", "")).casefold() in {"ok", "success", "completed"}`.
- `inspect_result_commit()` in `brain/result_commit_inspector.py` uses the same conversion.

A missing, non-string, or unknown receipt status is therefore treated as an ordinary failure. If the scheduler snapshot says `FAILED`, both checks can accept the pair instead of reporting malformed result data. This weakens the fail-closed boundary for malformed durable snapshots. Normal `AgentResult` construction rejects empty status, but recovery must still validate serialized/corrupted/migrated records independently.

**Required correction:** require a non-empty string status from the explicit accepted result-status vocabulary before deriving SUCCEEDED/FAILED; otherwise emit a typed malformed/unknown-status finding and block clean recovery. Add adversarial tests for missing, null, list/dict, and unknown status values paired with a FAILED scheduler record. No runtime source or tests changed in this audit pass.


## 3H. Operation request identity is not cross-checked against the journal

The live `CycleRuntime.recover()` calls `verify_operation_journal()`, but the verifier currently checks marker counts, marker sequence positions, row state and a few sequence-order constraints. It does **not** recompute `LocalEventStore.request_hash(op["kind"], op["request"])` and compare it with the row's stored `request_hash`; nor does it compare the `kind` and `request_hash` fields in the `operation_prepared` journal payload with the operation row. Later applied/committed/aborted marker payloads are also not checked against the row's operation kind.

This leaves a gap between "operation row has a marker at the expected sequence" and "operation row still represents the exact request whose intent was journaled." For example, a modified `operations.request` or `operations.kind` value can remain unreported if the state/sequence columns and journal markers are left intact. The journal's hash chain protects the event payload, but the operation table fields are separate SQLite rows and are not themselves included in that chain.

The runtime uses the stored `request_hash` for idempotent operation-ID reuse, so a mismatch between `request` and `request_hash` matters to the request-identity contract. This is a source-level integrity gap; no tampering scenario was executed.

**Required correction:** for every operation row, strictly validate request/result JSON types, recompute the request hash from the stored kind+request, and compare the prepare marker's kind/hash and every subsequent marker's kind/op_id against the row. Validate exact marker ordering and prohibit impossible state/marker combinations. Add tests that mutate only `request`, `kind`, and `request_hash` in the operations table while leaving the journal intact; recovery must return reconciliation-required, never a clean candidate. No runtime source or tests changed in this audit pass.


## 3I. Legacy checkpoint payload is not cryptographically bound to its journal anchor

`save_checkpoint()` stores `cycle_id`, journal sequence, serialized checkpoint payload and the journal event hash at that sequence. `load_checkpoint()` verifies the event chain and checks that the stored anchor hash matches the event at the stored sequence, but it does not checksum or otherwise bind the checkpoint payload to that anchor. The event hash authenticates the journal event, not the independent `checkpoints.payload` column.

Consequently, a valid-schema edit to `checkpoints.payload` that leaves `seq` and `event_hash` unchanged can be returned by `load_checkpoint()` without an integrity error. Legacy `RecoveryManager.recover()` then reconstructs its candidate from this payload. The newer `runtime_checkpoints` table does have a payload checksum, but this does not protect the separate legacy checkpoint table used by the legacy recovery path.

Existing `tests/test_local_event_store.py` tests event-chain tampering and checkpoint anchor consistency, but no test mutates only `checkpoints.payload` while preserving the anchor. Existing `tests/test_recovery_manager.py` tests invalid schema, not a valid-schema payload substitution.

**Required correction:** either retire the legacy checkpoint/replay path as part of the one-authority migration, or add a versioned checksum covering the complete legacy checkpoint payload plus its cycle ID and journal anchor, with explicit migration behavior for existing rows. Add a table-only valid-schema tampering test and ensure the legacy recovery candidate fails closed. Do not silently trust the event hash as a checkpoint-payload checksum. No runtime source or tests changed in this audit pass.


## 3J. Durable evidence rows are not reconciled against evidence journal markers

`_append_evidence_tx()` writes `evidence_recorded` / `evidence_updated` markers containing checksums and status-transition metadata, and the `evidence_records` table stores `recorded_seq`, payload and checksum. However, `load_evidence()` validates only that the decoded payload identity matches the row key and that the payload hashes to the checksum stored in that same row. It does not validate `recorded_seq` against the corresponding `evidence_recorded` event, nor replay/validate the `evidence_updated` checksum chain against the final row. `CycleRuntime.recover()` loads this table through `load_evidence()`; legacy `RecoveryManager` treats evidence markers as non-replayable metadata and only checks that each marker contains an evidence ID.

Thus, changing both an evidence row's payload and its adjacent checksum while leaving the append-only journal untouched can evade the current row-local checksum check; the journal contains the checksum history that should expose this mismatch, but no current recovery verifier binds the two. This is a source-level consistency gap, not an executed database-tampering reproduction.

**Required correction:** add a read-only evidence-journal verifier that checks every evidence row's `recorded_seq` against exactly one matching `evidence_recorded` event, validates the initial checksum, then applies each `evidence_updated` marker in order (previous checksum, new checksum, status transition) and requires the final checksum/status to match the row. Fail closed on orphan, duplicate, missing, reordered or malformed markers. Add table-only payload+checksum mutation tests and missing/duplicate marker tests. No runtime source or tests changed in this audit pass.


## 3K. Operator-facing recovery audit omits the operation-table integrity verifier

`CycleRuntime.recover()` explicitly calls `verify_operation_journal(store, cycle_id=...)` before classifying operations. In contrast, `recovery_audit.audit_recovery_path()` composes the legacy `RecoveryManager`, `inspect_journal_result_commits()`, cycle integrity and reconciliation checks, but does not call `verify_operation_journal()` and does not otherwise inspect `LocalEventStore.operations()`.

The operator-facing audit can therefore report `ready_for_operator_review=True` without checking whether the operation table agrees with its prepared/applied/committed/aborted journal markers. Its current tests use a `FakeStore` with no operation table API and a fake recovery manager, so they cannot detect this missing layer. This is distinct from the operation-row request-hash gap in §3H: even the existing sequence/state integrity verifier is not included in this audit composition.

**Required correction:** after the C05 source/policy audit, make the unified recovery audit compose one authoritative operation-journal verifier (and the evidence-journal verifier required by §3J), convert unavailable/malformed integrity reports into blockers, and add tests with mismatched operation rows/markers proving the operator audit cannot return ready. Do not duplicate validation logic in the audit wrapper. No runtime source or tests changed in this audit pass.


## 3L. Checkpoint writers are atomic, but the two recovery readers do not cross-validate checkpoint parity

The source review confirms an important positive property: CycleRuntime._persist_snapshot() calls save_runtime_checkpoint(), whose single SQLite transaction writes evidence markers/rows, the legacy checkpoints row (default legacy_checkpoint=True), and the checksummed runtime_checkpoints row. The current CycleRuntime call does not override that default. The operation prepare/apply/commit/abort methods likewise write their event marker and operation-row transition inside one transaction; evidence record/update markers and evidence rows are also written transactionally. PRAGMA synchronous=FULL is configured, while the source explicitly disclaims proof of hardware/power-loss guarantees.

However, the readers remain independent: CycleRuntime.recover() loads runtime_checkpoints, while legacy RecoveryManager.recover() loads checkpoints. Neither reader compares the two rows' checkpoint identity, payload, and journal anchor when both exist. The writer's normal transaction prevents ordinary partial-write divergence, but the separate readers can still present different candidates after table-level corruption, migration, manual repair, or a future call that opts out of the legacy row. This is an architectural parity gap that reinforces the need for one recovery authority; it is not evidence that the current atomic writer routinely produces split rows.

Required C05 decision: either retire the legacy reader/table in the one-authority migration, or add an explicit compatibility/parity verifier while both formats coexist. Do not duplicate two independent recovery authorities indefinitely. Add tests for divergent legacy/runtime checkpoint rows and for the intentional legacy_checkpoint=False mode if that mode remains supported. No runtime source or tests changed in this audit pass.


## 3M. Recovery replay allowlist is fail-closed with respect to external work

The legacy RecoveryManager source confirms that only state_patch, steps_updated, evidence_ids_updated, budget_snapshot_updated, and lifecycle_transition are replayable state events. Operation-envelope and evidence markers are inspected as metadata; unknown event types raise ReplayError. No handler invokes an agent, tool, network action, or external side effect. Existing tests explicitly assert that an execute_external event is rejected and that an EXECUTING checkpoint requires reconciliation.

This supports the no-external-replay invariant for the inspected legacy recovery implementation. It does not make the legacy manager the preferred long-term authority: its operation/evidence marker interpretation is still weaker than the integrity checks required by C05, and the complete repository-wide callsite inventory remains outstanding.

Audit status: source-level confirmation only; no runtime behavior was changed and no tests were run by this audit pass.


## 3N. Recovery entry points and result-commit validators still disagree on abort semantics

A fresh source read of the current branch confirms the split is active in code:

- `RecoveryManager.recover()` consumes result-commit markers as an envelope. It opens on `result_commit_prepared` and removes the task from `open_operations` on either `result_commit_committed` or `result_commit_aborted`. It validates the task ID but does not require `compensation_succeeded is True` for an abort.
- `journal_integrity._envelope_issues()` likewise treats every abort as a closed attempt. It deliberately permits a new prepare after an abort.
- `journal_commit_inspector.inspect_journal_result_commits()` adds every terminal marker, including abort, to a permanent `terminal` set. A later prepare for that task is therefore rejected, even when the preceding abort says compensation succeeded.
- Both inspectors currently validate marker sequence/shape but do not validate the compensation flag. The existing retry-after-abort test exercises `verify_operation_journal()`, not parity with `inspect_journal_result_commits()` or `RecoveryManager`.

This is a confirmed cross-module policy disagreement and a confirmed omission of the explicit compensation outcome from downstream classification. It does not prove that the composed audit always returns clean for every failed-compensation fixture; state/scheduler consistency can independently detect some mismatches. The missing coverage is a structurally matching state/scheduler snapshot paired with a false, missing, or malformed compensation flag.

**C05 requirement:** define one shared result-commit transition validator. Only strict boolean `compensation_succeeded is True` may close an aborted attempt as compensated and permit a retry under policy. False, missing, null, string, or other malformed values must remain unresolved. A committed result remains terminal and cannot be retried. All readers/auditors must consume the same validator and return equivalent findings.

## 3O. Operation journal verifier does not bind operation request identity or marker payload identity to the row

The current `verify_operation_journal()` rebuilds marker positions by operation ID and compares required marker sequence numbers against the operation row. It does not:

- recompute `LocalEventStore.request_hash(op["kind"], op["request"])` and compare it with `op["request_hash"]`;
- compare the `kind` and `request_hash` in the `operation_prepared` event payload with the operation row;
- compare the `kind` in applied/committed/aborted event payloads with the row's kind;
- strictly validate the serialized request/result field types before using them in classification.

The event hash chain authenticates event contents, but does not by itself bind independently mutable operation-table fields to those contents. This is a source-level integrity gap, not a tampering experiment performed in this pass.

**C05 requirement:** verify canonical request hash and every operation marker's op_id/kind/request_hash relationship against the row; reject malformed row types and mismatched marker payloads with typed findings. Add table-only mutation tests that leave the event journal unchanged.

## 3P. The read-only RecoveryAudit still defaults to the legacy replay reader and does not compose operation/evidence integrity verification

The current `recovery_audit.audit_recovery_path()` selects `RecoveryManager()` by default, then calls `inspect_journal_result_commits()` and cycle snapshot integrity/reconciliation. It does not call `verify_operation_journal()`, inspect the `operations` table, or reconcile `evidence_records` with `evidence_recorded/evidence_updated` journal history.

The existing `tests/test_recovery_audit.py` fake store exposes only `verify`, `load_checkpoint`, and `events`; its fake manager returns a synthetic clean candidate. Thus those tests verify composition shape and input immutability, not the operation/evidence table integrity boundary.

**C05 requirement:** RecoveryAudit must compose the single canonical integrity verifier and fail closed if any required store capability or report is missing, malformed, incomplete, or inconsistent. Tests must use a real temporary LocalEventStore for at least one clean path and one table/journal mismatch per durable record family.

## 3Q. Evidence writes are transactionally paired, but reads only verify row-local checksum

The current `_append_evidence_tx()` writes `evidence_recorded` / `evidence_updated` markers and the corresponding `evidence_records` row in the same SQLite transaction. This is a positive write-path guarantee. However, `load_evidence()` validates strict JSON, row identity, and the checksum stored beside that row; it does not replay the journal's initial checksum and ordered update chain or compare the final journal checksum/status with the row.

Therefore the existing row-local check does not detect a coordinated table-only change to both payload and checksum while the journal remains unchanged. This is a source-level finding, not an executed mutation test.

**C05 requirement:** implement one read-only evidence journal verifier: exactly one initial `evidence_recorded` marker per row, validate its checksum and sequence; apply ordered `evidence_updated` markers with matching `previous_checksum`, `checksum`, and status transition; compare final checksum/status with the row. Reject missing, duplicate, orphan, reordered, malformed, and forked histories.

## 3R. Recovery protocol emits duplicate terminal decision steps with multiple safe finalization candidates

The current `CycleRuntime.recover()` appends a `decide/FINALIZED` step inside the loop over finalization candidates. With more than one candidate it can emit multiple `decide` entries, while `recovery_protocol.STEPS` and its documentation require each step name exactly once. Existing protocol tests cover clean recovery and one finalization candidate, not multiple candidates.

**C05 requirement:** collect all bookkeeping finalization outcomes, then emit exactly one terminal decision step with an aggregate verdict. Add a two-or-more-candidate regression test.

## 3S. C00 recovery/persistence audit disposition

The source pass now covers the operation/evidence/checkpoint write boundaries, both checkpoint readers, both recovery implementations, the integrated RecoveryAudit, operation-journal verification, result-commit inspectors, evidence loading, and the relevant test fixtures. Confirmed positives: SQLite transaction pairing for operation/evidence/checkpoint writes; WAL with `synchronous=FULL`; explicit refusal of unknown replay event types; legacy recovery's explicit local-state replay allowlist; current runtime recovery does not invoke workers or external tools.

C00 remains **PARTIAL** rather than closed: repository-wide callsite inventory and a reproducible test run are still not established in this session. No runtime source or tests changed in this audit pass. All newly listed defects are source-level findings, not reproduced runtime exploits.


## 3T. Repository-wide Python caller inventory completed

The `brain-v2` Git tree contains 157 Python files: 84 non-test source files and 73 files under `tests/`. All 84 non-test source files and all 73 test Python files were fetched and scanned for the recovery/checkpoint/evidence symbols used in this audit (`RecoveryManager`, `CycleRuntime`, `load_checkpoint`, `load_runtime_checkpoint`, `verify_operation_journal`, `load_evidence`, `save_evidence`, `save_runtime_checkpoint`, `audit_recovery_path`, and `.recover(`).

Production-source matches are confined to:
- `brain/cycle_runtime.py`: runtime writer, runtime checkpoint reader, operation verifier call, durable evidence reader, and `CycleRuntime.recover()`.
- `brain/journal_integrity.py`: `verify_operation_journal()`.
- `brain/local_event_store.py`: legacy/runtime checkpoint, operation, and evidence persistence APIs.
- `brain/recovery_audit.py`: default construction/call of legacy `RecoveryManager` and result-commit audit.
- `brain/recovery_manager.py`: legacy checkpoint reader/replay.
- `brain/recovery_protocol.py`: protocol documentation reference to `CycleRuntime.recover()`.
- `brain/runtime_reconciliation.py`: checkpoint/evidence reads used by the runtime reconciliation helper.

No other production Python file contains these direct call patterns. The live Terminal/Pult entrypoint paths were separately inspected in C00 and do not instantiate either recovery service. The test-side references are confined to the runtime harness/child processes and the recovery, journal, checkpoint, durability, and reconciliation test modules identified in the external review packet.

This closes the **Python source/test caller inventory** for the searched symbols. It does not prove absence of dynamic imports/reflection, non-Python integrations, or call patterns outside the searched symbol set. The repository tree contains no root `main.py`; the earlier fetch attempt for that path returned 404.

**C00 disposition:** source inventory and recovery/persistence source pass are complete. C00 remains **PARTIAL / TEST BASELINE BLOCKED** because ChatGPT has not executed the prescribed suite in a reproducible checkout, and the repository does not currently declare a dedicated test dependency manifest. No runtime source or tests changed.


## 3U. Test reproducibility gap addressed; CI run pending

After the static caller inventory, the test setup was inspected against `AGENTS.md`. The prescribed command is `python -m pytest tests/ -x -q`, but neither `requirements.txt` nor `requirements-training.txt` declared pytest, and no `requirements-dev.txt`, `pyproject.toml`, `setup.cfg`, or `tox.ini` existed. There was also no workflow under `.github/workflows/`.

A minimal test-environment setup was added on `brain-v2` only:
- `requirements-dev.txt` includes the application requirements and `pytest>=8.0,<10.0`.
- `.github/workflows/aca2-tests.yml` runs the canonical pytest command on pushes and pull requests targeting `brain-v2` only; it has read-only contents permission and no secrets.
- README test instructions now match `AGENTS.md`; historical test-count claims were removed in favor of actual CI output.
- README skill-synthesis claims and command references were corrected to match the fail-closed implementation.
- Two test methods in `tests/test_local_event_store.py` were moved above the `if __name__ == "__main__"` guard so pytest can collect them. This is a test-only correction; no runtime behavior changed.

GitHub Actions run 3 was observed in `in_progress` at commit `5d4c68ab6e40c1c60f0a437ac1f1297fcb115f09`. No passing/failing test result is claimed until the run completes and its job logs/count are inspected. C00 remains PARTIAL / CI VERIFICATION PENDING.


## 3V. C00 closure — source baseline and full test baseline established

GitHub Actions workflow run 3 completed successfully for commit `5d4c68ab6e40c1c60f0a437ac1f1297fcb115f09`:

- Command: `python -m pytest tests/ -x -q`
- Environment: GitHub-hosted Ubuntu runner, Python 3.12.16, pytest 9.2.0
- Result: **672 passed in 13.65s**
- Job: https://github.com/RomanStepanov55/Ai_assistantALT/actions/runs/47071511638
- Job log confirms successful dependency installation and full-suite completion.

The two event-cursor tests previously nested under the script guard were moved into the test class before the guard; they are now included in the collected suite. The later commits after the passing test commit changed only documentation/README, not runtime or test code. A newer docs-only push also triggered a redundant CI run; the passing run above is the verified full suite for the current runtime/test snapshot.

**C00 status: COMPLETE (audit baseline).** This closes the repository baseline, Python caller inventory, recovery/persistence source inventory, and reproducible test baseline. It does not mean the recovery defects listed in 3N–3R are fixed; those findings are carried forward into C05. No runtime behavior was changed in C00. One test file was corrected for collection.
