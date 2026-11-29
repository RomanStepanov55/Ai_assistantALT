# ACA 2.0 migration blueprint — continuation (2026-11-30)

This is the migration direction agreed in earlier design discussions; it is not a claim that the kernel already exists in this legacy repository.

## Non-negotiable direction
- ACA 2.0 is a separate cognitive kernel, not a wrapper around legacy mind/decision/selfdev.
- Keep the existing app functional during migration. Integrate legacy modules through explicit adapters; quarantine unsafe/self-development execution.
- One authoritative owner for each mutable state: CycleController (lifecycle), CognitiveStateManager (current state), PlanningCoordinator (plan), AgentScheduler (assignments), CompletionManager (completion), EvidenceStore (evidence/provenance), MemoryManager (durable knowledge), ContextEngine (context selection), PromotionGate (self-development), BudgetManager (resource budgets).
- Local/offline-only architecture in this repo; no cloud services or third-party runtime models.
- Never restore the removed game layer.

## Kernel contracts (initial)
### Cycle state
Cycle identity, task and intent, goal/constraints, success criteria, lifecycle state, checkpoint, plan, assigned agents, claims/evidence, uncertainties, budget, cancellation/recovery metadata, timestamps and schema version.

Lifecycle is bounded and explicit: CREATED → UNDERSTANDING → RETRIEVING → REASONING → PLANNING → DELEGATING → EXECUTING → VERIFYING → REFLECTING → COMPLETED. WAITING, PAUSED, FAILED, CANCELLED and RECOVERING are separate states. A cycle cannot claim COMPLETED merely because steps ran; CompletionManager checks evidence and criteria.

### Agent result
Structured rather than unstructured messages: agent/task/cycle IDs, status, claims, evidence refs, assumptions, uncertainties, errors, confidence, budget consumed, and timestamps. Multiple agents backed by the same model do not count as independent evidence.

### Evidence
Stable ID, claim linkage, source type/location, captured timestamp, freshness, content hash where practical, support/contradiction/inconclusive status, confidence and validation method. Evidence and memory are separate: memory may summarize evidence but cannot erase its provenance.

### Checkpoint and recovery
Versioned checkpoint; validate schema, integrity, cycle identity and ownership before restoring. Recovery reconciles checkpoint with event history but EventLog is not authoritative state. Events should be idempotent and checkpoints safe to replay. Preserve conflicting history; quarantine malformed state instead of silently rewriting it.

### Budgets
Per-cycle limits for elapsed time, retries, model calls/tokens, concurrency and memory. Cancellation and deadline propagation. No executor may exceed its budget without an explicit state transition. ResourceGovernor pacing alone is not a hard budget.

### Self-development
Proposal → isolated experiment → frozen baseline/evaluation set → repeated measurements → uncertainty and regression/security gates → versioned promotion → rollback. No generated Python in the main process. No self-vote as independent evidence. Changes to core architecture require evaluation and human approval; ordinary routine cycles remain autonomous within configured bounds.

### Memory and active topic
Layers: working, episodic, semantic, procedural, self and active topic. Knowledge graph links people/projects/tasks/ideas/facts/sources with provenance and conflict edges. Topic memory has explicit relevance and expiry; unrelated tasks should not silently contaminate the active context. User data/account data and style imitation require consent before using them in development or task cycles as previously agreed.

## Migration order (incremental)
1. **Phase 0 — contract inventory / baseline (OPEN):** audit current imports, state owners, mutation paths, tests and runtime; baseline must be reproducible. Do not mark complete without test evidence.
2. **Phase 1 — contracts and interfaces:** implement schema-versioned state, result, evidence, checkpoint and budget contracts, independent of legacy internals.
3. **Phase 2 — kernel lifecycle:** CycleController, state manager, completion checks and recovery; add state-transition tests.
4. **Phase 3 — routing/context:** intent routing, context builder/ranker/budgeter and memory adapters.
5. **Phase 4 — bounded agent scheduling:** coordinator/registry, adaptive concurrency within limits, cancellation and checkpoints.
6. **Phase 5 — evidence and multimodal:** OCR/visual observers and evidence validation; images and outputs require provenance and uncertainty.
7. **Phase 6 — controlled learning:** evaluation protocol and PromotionGate; legacy selfdev/neuro_lab remain isolated until gates are verified.
8. **Phase 7 — explorer and observability:** interactive Knowledge Graph explorer, cycle timeline, evidence/conflict inspection, budget and verification status.

## Phase 0 blockers
The code audit and test baseline are not yet complete; current repository architecture remains legacy. The documents in this branch record audits only. This blueprint should be treated as an implementation target and tracked as incomplete.
