# ACA continuation audit: autonomy and task planning (2026-11-30)

## Scope and constraints
Source inspection of `brain/autonomy.py`, `brain/task_planner.py`, `brain/resource_governor.py`, `brain/consolidation.py`, and the cognition grounding implementation/tests on `brain-v2`. This is a legacy-agent audit, not a claim that the separate ACA 2.0 kernel has been implemented. Repo rules remain: local-only; no cloud/runtime external models; no game code; no direct main-branch edits.

## Findings (confirmed from inspected source)
- **A1 — metrics are weak proxies:** helpfulness is approvals/examples (curation rate, not direct response quality); memory_health uses a simple ratio of conflict/outdated entries and does not measure source integrity, retrieval correctness or importance.
- **A2 — experiment design can confound:** a selfdev proposal may change review rounds, but the measured helpfulness ratio can change due to user curation, sample mix and volume, not just model response quality. Baselines lack a frozen evaluation set/control in the inspected implementation.
- **A3 — routine schedule is ephemeral:** `_last_routine` is in-memory; after restart, routine due state resets. The selfdev ledger persists experiment timestamps, but routine scheduling state is not shown as durable.
- **A4 — task planner is mostly a heuristic scaffold:** keyword matching selects fixed steps; `finish_step` accepts success/reward but the inspected code does not use reward or success to adapt the plan; lesson reuse matches parameter-key substrings rather than task semantic similarity.
- **A5 — resource governor is narrow:** token-bucket pacing controls routine admission, but the inspected implementation does not itself enforce per-cycle time, memory, or cancellation budgets on work already running.
- **A6 — grounding is numeric token matching:** useful warning heuristic, but numbers are not semantically linked to specific claims or evidence spans. Do not treat confidence labels as semantic verification.
- **A7 — consolidation's subject-prefix heuristic is coarse:** first two tokens can group unrelated facts or miss semantically equivalent claims; it should nominate conflicts with provenance and confidence, not make definitive truth judgments.

## Priority direction
1. Define a stable evaluation protocol: frozen test set, metric definition, minimum sample size, confidence/uncertainty and rollback evidence; separate user approval from task-quality evaluation.
2. Persist routine/checkpoint state with versioned schema and safe restart reconciliation.
3. Task plans need explicit success criteria, evidence/result records and recovery/idempotency; heuristics should propose, not be authoritative.
4. Resource budget must be explicit per cycle (deadline, retries, token/model-call count, cancellation, checkpoint) and enforced at the executor boundary.
5. Grounding should eventually move from number matching to claim/evidence records with source, location, status, uncertainty and freshness.
6. Memory conflict handling should preserve both claims and provenance, and only nominate conflicts for review/verification.

## Verification limits
This audit is based on reading source and tests through GitHub. No local execution or full test suite was available in this session. Findings above are code-level observations, not runtime test results.
