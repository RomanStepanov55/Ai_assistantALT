# ACA 2.0 — C05 External Adversarial Review Packet

**Purpose:** provide a complete, branch-specific review package. This packet directly addresses the previous review's access failure: ACA 2.0 work is not on the repository default branch.

## 1. Exact target

- Public repository: https://github.com/RomanStepanov55/Ai_assistantALT
- Default branch: `main`
- **Review branch: `brain-v2`**
- Latest Grok-reviewed runtime/test snapshot: `3cd6ded27636e02cb909cca99dc11bb37f266cec`
- Exact documentation snapshot for this review packet: `6fd657f23cf8defd6fe6f65f89cdef8e482a325a` (the packet update itself follows in the next commit)
- Branch tree: https://github.com/RomanStepanov55/Ai_assistantALT/tree/brain-v2
- Runtime and test files are unchanged from the reviewed snapshot; all subsequent changes through the documentation snapshot above are documentation-only.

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
| [brain/task_orchestrator.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/task_orchestrator.py#L200) | Scheduler finish mutation order |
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
9. Are there missing adversarial tests beyond the 53 cases in the current contract?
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

The current C05 source audit and contract include findings C05-SRC-15–23 and a 53-case test matrix. In particular:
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

[Open the C05 adversarial test implementation plan](ACA2_C05_TEST_IMPLEMENTATION_PLAN_2026-12-03.md). It maps the contract's 53 cases to proposed pytest modules, fixtures, raw-database mutation tests, crash/multiprocess scenarios and existing test modules to extend. This plan is not implemented; the existing 672-test suite is only the baseline.


## 11. Second CI confirmation

The full suite also passed after the C05 audit/contract updates: [GitHub Actions run 38](https://github.com/RomanStepanov55/Ai_assistantALT/actions/runs/47072915415), commit `89f6827850257126df70198dc23653c424427c68`, **672 passed in 8.09s**. No runtime or test files changed after this passing run; subsequent changes were docs/packet updates.


## 12. Independent review results and current reconciliation

The first two Grok reviews returned ACCEPT WITH CONDITIONS. The latest review rechecked `brain-v2` at `3cd6ded27636e02cb909cca99dc11bb37f266cec` and returned **ACCEPT WITH CONDITIONS** again. The reviewer states that six of the previous seven conditions are substantively closed, but six new contract gaps remain. No tests were run by Grok; the 672-pass result remains the GitHub Actions run cited above, not a local test execution by the reviewer.

The latest six conditions and the corrections now in the contract/test plan are:

1. **Compensation proof self-certification:** prepare-time live owner snapshots and validator-computed digests are durably fixed in `result_commit_prepared` before mutation. The abort marker cannot introduce its own baseline or after digest. The validator obtains the post-compensation live owner snapshots under owner locks and the same `BEGIN IMMEDIATE` transaction, computes the digest itself, and validates the exact owner revision transition. Reopen/reconstructed state cannot create proof.
2. **External outcome escape:** `ATTACH_EVIDENCE` has no exception. `external_outcome_status` remains UNKNOWN for every C05 inspection/response; an independent verifier is outside C05.
3. **Cycle aggregate:** any IN_PROGRESS operation, review/refusal finding, unresolved abort, finalization candidate, incomplete scan or partial finalization blocks cycle-level CLEAN.
4. **Kind-aware finalization:** strict `accepted is True` is required only for `ingest_result`; non-ingest operations require `accepted` to be absent, and absence is normal.
5. **Finding-code consistency:** the conflicting secondary fallback is removed. Unknown codes default only to `RECOVERY_REFUSED`; `CROSS_PROTOCOL_STATE_MISMATCH` is refusal-only and incomplete cross-protocol states use separate review-only codes.
6. **Expiry source/type:** one SQLite UTC epoch-seconds timestamp is read inside each `BEGIN IMMEDIATE` confirmation transaction; `expires_at_utc_epoch_seconds` is a strict non-bool integer; equality is stale.

The contract acceptance matrix and detailed test plan both now contain every ID T01–T53, including T27's crash-after-prepare case. A document-level ID scan confirms full set parity; this is not a test execution. The test plan now covers T01–T53. T49 tests compensation proof against self-certification; T50 tests cycle aggregation and partial finalization; T51 tests non-ingest finalization; T52 tests the closed finding-code registry; T53 tests the strict SQLite expiry representation. T45 continues to assert that attaching receipts/acknowledgements never raises the C05 external-outcome status. T42 also separates malformed proof schema/source/revision transition (`RECOVERY_REFUSED`) from missing or unverifiable compensation evidence (`UNRESOLVED_ABORT` / `REVIEW_REQUIRED`), with disjoint finding-code mappings. T28 now checks the exact per-cell finding code: terminal contradictions are refusal-only `CROSS_PROTOCOL_STATE_MISMATCH`; incomplete but non-contradictory pairs use review-only `OUTER_INNER_STATE_INCOMPLETE` or `MISSING_NONTERMINAL_MARKER`.

Read the full [C05 Grok Review Reconciliation](ACA2_C05_GROK_REVIEW_RECONCILIATION_2026-12-03.md), [Recovery Integrity Contract](ACA2_C05_RECOVERY_INTEGRITY_CONTRACT_2026-12-03.md), and [Adversarial Test Implementation Plan](ACA2_C05_TEST_IMPLEMENTATION_PLAN_2026-12-03.md).

**Current status:** C05 remains design-only and is not frozen. No C05 runtime or test implementation has changed, and no tests have been run for this revision. The current review target is the exact documentation snapshot `63ddcbe57288ab7c0742af08a86811b7753b35c7`; packet metadata is committed immediately after that snapshot. Reviewers should inspect the branch-specific documents and report whether each of the six conditions is fully closed, identify any remaining contradiction or implementation impossibility, and give one final verdict. `main` remains untouched.
