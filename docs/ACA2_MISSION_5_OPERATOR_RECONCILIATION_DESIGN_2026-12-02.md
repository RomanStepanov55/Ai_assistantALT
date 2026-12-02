# ACA 2.0 — Mission 5: Operator-driven Reconciliation & Unified Recovery

Date: 2026-12-02  
Status: design baseline; implementation not yet started  
Target branch: `brain-v2`  
Parent: Mission 4 documentation commit `74e33ec2c6799713a7a305a52c70e26d992c48b6`

## 1. Purpose

Mission 4 made recovery conservative and inspectable: it verifies durable state, validates evidence and the journal, reconstructs owners, and refuses to guess when the result is ambiguous. It intentionally does not mutate a cycle in `MANUAL_REVIEW`.

Mission 5 defines the missing operator workflow and removes the split recovery story between `CycleRuntime.recover()` and the legacy `RecoveryManager` replay path.

The goal is not to make recovery more permissive. The goal is to make exceptional decisions explicit, auditable, repeatable, and impossible to confuse with proof that an external action occurred.

## 2. Non-negotiable invariants

1. **No external replay.** Recovery and reconciliation never rerun workers, tools, network actions, publishing, sending, purchases, or other external work.
2. **No inferred truth.** A journal marker, operation row, checkpoint, receipt, or operator acknowledgement proves only what that record actually represents.
3. **Fail closed.** Unknown schema, invalid hash chain, missing required data, contradictory terminal markers, stale preview, or unrecognized resolution type must refuse mutation.
4. **Append-only decision history.** An operator decision is a new durable event. It never edits or deletes the evidence that caused the incident.
5. **Preview before mutation.** Every mutating resolution requires a preview bound to the exact cycle generation, issue fingerprint, policy version, and proposed action.
6. **Idempotency.** Repeating the same confirmed request cannot create a second logical resolution or duplicate terminal markers.
7. **Least privilege.** Inspection is read-only. Mutations are limited to a small explicit command set; no arbitrary SQL, state patch, or free-form status setter.
8. **One recovery authority.** New and legacy recovery entry points must converge on one validator and one decision policy.
9. **Bounded work.** Recovery, replay validation, and issue enumeration have explicit row/event/time limits and return an incomplete result rather than silently truncating.
10. **Local-first.** No cloud service, third-party runtime model, or external network dependency is introduced.
11. **No main-branch changes.** Development and documentation remain on `brain-v2`; `main` is deployment-sensitive.

## 3. Terminology and trust boundaries

- **Finding:** an observation produced by integrity, checkpoint, evidence, budget, or invariant validation.
- **Incident:** a stable grouping of findings for one cycle and one durable generation.
- **Resolution proposal:** a typed, non-mutating plan describing exactly which findings it addresses and which remain.
- **Resolution decision:** the operator's confirmed choice, stored as an append-only event.
- **Reconciliation:** deterministic bookkeeping that applies a previously authorized decision when all preconditions still hold.
- **External outcome:** what happened outside ACA2. Recovery cannot establish it unless supported by independently verifiable evidence.

The system must distinguish these concepts in names, types, API responses, logs, and documentation. Avoid ambiguous booleans such as `success=True` when the result means only that a bookkeeping record was appended.

## 4. Proposed operator interface

The initial interface is a Python API and CLI-friendly service boundary. A UI can be added later without changing the domain contract.

### Read-only operations

- `inspect_cycle(cycle_id)`: produce a bounded incident report.
- `list_reconciliation_cases(cursor, limit)`: enumerate unresolved cases with stable pagination.
- `preview_resolution(cycle_id, resolution_request)`: validate and return a proposal; performs no writes.
- `explain_finding(finding_id)`: return provenance, affected invariants, related journal sequences, and safe next actions.

### Mutating operation

- `confirm_resolution(proposal_id, confirmation)`: apply one still-valid proposal transactionally.

There must be no public `set_status`, `force_commit`, `ignore_integrity_error`, `repair_checkpoint`, or equivalent escape hatch.

## 5. Resolution taxonomy

The exact enum names may change during source audit, but semantics must remain narrow.

| Resolution kind | Intended meaning | What it must never mean |
| --- | --- | --- |
| `ACKNOWLEDGE_UNCERTAINTY` | Operator records that the unresolved outcome is known to remain uncertain; case is closed from active queue only if policy permits. | It does not assert that external work succeeded. |
| `ABANDON_CYCLE` | Stop pursuing the cycle and preserve its incomplete/failed status with an audit reason. | It does not erase tasks, evidence, or events. |
| `ATTACH_EVIDENCE` | Add a new evidence record with provenance to support a future re-evaluation. | It does not upgrade contradicted/expired evidence in place. |
| `RECLASSIFY_BOOKKEEPING` | Resolve a specific, mechanically provable bookkeeping discrepancy under a narrowly defined rule. | It cannot override a broken hash chain or manufacture missing external receipts. |
| `DEFER_REVIEW` | Keep the case unresolved and schedule/record a later review marker if scheduling is available. | It does not count as completion. |

Some findings must be **non-resolvable by operator command** in Mission 5: broken journal hash chain, unknown schema version, invalid checkpoint checksum, contradictory terminal markers without authoritative evidence, or a missing durable record required to establish state. These remain `RECOVERY_REFUSED` or `MANUAL_REVIEW` with an explicit refusal reason.

A policy matrix must map each finding code to: inspectability, allowed resolution kinds, required evidence, whether two-person approval is required, and terminal outcome. Do not invent permissive mappings merely to make every case closable.

## 6. Preview/confirm protocol

A proposal must include:

- `proposal_id` and idempotency key;
- `cycle_id`, current checkpoint generation, journal head sequence/hash;
- canonical issue fingerprint over sorted finding codes and relevant record identities;
- policy/schema version;
- requested resolution kind and normalized parameters;
- exact findings addressed and findings left unresolved;
- required evidence references and their current status;
- expected database writes and expected terminal classification;
- expiry/validity boundary and refusal reasons.

Confirmation must re-read durable state inside a write transaction and compare all preconditions. If generation, journal head, issue fingerprint, evidence status, or policy version changed, reject with `STALE_PROPOSAL`; require a fresh inspection and preview. Never silently rebase a human decision onto changed state.

The confirmation record must include actor identity as supplied by the local application, timestamp, reason, proposal digest, idempotency key, policy version, and resulting event sequence. The system must not impersonate the user or infer identity from account data. If actor identity is unavailable, record an explicit local-operator/unknown actor according to policy rather than inventing a person.

## 7. Transaction and state transition rules

- A confirmed decision and its audit event are committed atomically.
- The write uses the same SQLite transaction discipline and concurrency preconditions established in Mission 4.
- The transaction must not partially close an incident or mutate operation state if any required insert/update fails.
- A uniqueness constraint must protect idempotency keys and proposal IDs.
- The operation must append a resolution event; prior events remain immutable.
- After commit, the runtime recomputes the incident from durable state. The API returns the new classification and remaining findings.
- If the transaction result is ambiguous to the caller, a retry with the same idempotency key returns the already-recorded decision; it must not append another.
- A stale writer or competing process must receive a typed conflict, not overwrite the latest generation.
- Any resolution that would require rerunning external work is rejected.

## 8. Unifying legacy and current recovery

Mission 5 must begin with a source-level inventory, not an assumed rewrite.

Required sequence:

1. Map every caller and entry point for `CycleRuntime.recover()`, `RecoveryManager`, journal replay, checkpoint restore, and any startup recovery hook.
2. Record the state each path reads, writes, trusts, and can reconstruct.
3. Define one canonical recovery report and finding vocabulary.
4. Extract shared pure validation/classification logic where practical.
5. Make the legacy path delegate to the canonical validator, or place a narrowly scoped compatibility adapter in front of it.
6. Preserve old on-disk formats through explicit versioned migration/adapter logic; do not silently reinterpret historical records.
7. Remove duplicate recovery logic only after callers are migrated and compatibility tests prove equivalent or safer behavior.
8. Add a guard/test ensuring there is exactly one authoritative mutation/finalization path.

No large rewrite. No deleting legacy data. No automatic replay of legacy external actions.

## 9. Required testing

Tests must be deterministic and use temporary local databases.

### Policy and contract tests
- Every finding code has an explicit policy mapping or an explicit non-resolvable classification.
- Unknown resolution kinds and malformed parameters are refused.
- Preview is read-only.
- Proposal binds to generation, journal head, issue fingerprint, and policy version.
- Expired/stale proposals are refused.
- No resolution can convert uncertainty into a claim of external success.

### Transaction and concurrency tests
- Decision event and incident state commit atomically.
- Forced failure at every write boundary rolls back the complete transaction.
- Two processes confirming the same proposal/idempotency key produce one logical decision.
- Two different proposals based on the same generation cannot both mutate it.
- A process killed during confirmation leaves either no decision or one complete decision, never a partial one.
- Retrying after ambiguous client response is idempotent.

### Recovery unification tests
- Legacy and current entry points produce equivalent canonical findings for equivalent durable state.
- Both reject corrupted hash chains, missing required checkpoints, contradictory markers, and unsupported schema versions.
- No path invokes workers or external tools.
- Historical records remain readable through explicit version adapters.
- Only one code path can finalize APPLIED bookkeeping.

### End-to-end scenarios
- Clean recovery needs no operator decision.
- A resolvable bookkeeping discrepancy requires preview and explicit confirmation.
- An unresolved external outcome remains uncertain after acknowledgement.
- New evidence creates a new provenance record and triggers re-evaluation without rewriting old evidence.
- A non-resolvable integrity failure remains refused even after an operator attempts to override it.

The agent must run the full repository suite and report exact commands, counts, duration, and environment. Do not report authored tests as executed. If a test cannot run, state why.

## 10. Interview and project requirement traceability

The retained interview record is a reconstructed summary, not a verbatim transcript. Mission 5 must consult it and must not invent missing answers or claim that all 30 answers have been recovered.

| Retained requirement | Mission 5 consequence |
| --- | --- |
| Iterative understanding, reasoning, research, verification, reflection | A resolution is followed by fresh validation; the original goal and success criteria remain visible. |
| User intervention only for genuinely critical or unresolved situations | Clean cases are automatic; only explicitly permitted ambiguous cases reach operator review. |
| Hard limits, checkpoints, cancellation, recovery | Preview, confirmation, reconciliation and recovery are bounded and checkpoint-aware. |
| Evidence provenance and uncertainty | New evidence is additive and provenance-bearing; uncertainty cannot be acknowledged away as fact. |
| Second-brain links retain provenance and conflicts | Resolution events link to findings, evidence, tasks, cycle and source records. |
| Autonomy with user control | Human decisions are explicit, scoped, revocable only through a new audited decision, and never inferred. |
| User/account data and identity/style require permission before use in development cycles | Operator identity and private/account data are not mined for learning; any such use requires a separate explanation and permission. |
| Local/offline-first architecture and no arbitrary generated-code execution | No cloud dependencies, no external model, no executable repair scripts. |

## 11. Scope boundaries

Mission 5 does **not** implement:
- general-purpose self-repair or arbitrary database editing;
- distributed/multi-host transactions;
- power-loss guarantees;
- caller-independent token accounting (O7);
- automatic external outcome verification;
- a full UI for the Brain Observatory;
- learning from operator decisions without a separate consent and data-governance design.

O7 remains a separate future workstream. Operator resolution must not be used to hide resource-accounting gaps.

## 12. Deliverables and acceptance criteria

Required deliverables:

1. Source audit of all recovery entry points and caller graph.
2. Finding-to-resolution policy matrix.
3. Typed proposal/confirmation contracts.
4. Append-only decision event and transactional/idempotent confirmation path.
5. One authoritative recovery validation/finalization path with explicit legacy adapter/migration.
6. Tests listed in section 9.
7. `docs/ACA2_MISSION_5_OPERATOR_RECONCILIATION_2026-12-02.md` with reproduced defects, design decisions, changed files, exact test evidence, limitations and remaining risks.
8. Update the existing ACA2 project ledger after identifying its actual path; do not create a duplicate ledger.
9. Commit on `brain-v2`, then read back the changed files and commit metadata from GitHub.

Acceptance requires:
- no unsafe override or external replay path;
- stale proposals and concurrent confirmations are refused safely;
- a resolution decision is durable, append-only and idempotent;
- unresolved uncertainty remains represented as uncertainty;
- legacy and current recovery converge on the same validator;
- tests prove the above and the full suite is green;
- documentation distinguishes verified guarantees from assumptions and untested conditions.

## 13. Implementation order

1. Repository audit and call graph.
2. Findings taxonomy and policy matrix.
3. Proposal and confirmation contracts.
4. Durable decision event and atomic confirmation.
5. Recovery unification adapter.
6. Adversarial/concurrency/crash tests.
7. Full test suite, documentation, ledger update, commit and read-back.

Do not begin with the mutating API before the source audit and policy matrix are complete. If an existing contract conflicts with this design, document the conflict and preserve the stricter safety invariant until it is resolved.
