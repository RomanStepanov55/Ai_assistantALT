# ACA 2.0 — C05 External Adversarial Review Packet

**Purpose:** provide a complete, branch-specific review package. This packet directly addresses the previous review's access failure: ACA 2.0 work is not on the repository default branch.

## 1. Exact target

- Public repository: https://github.com/RomanStepanov55/Ai_assistantALT
- Default branch: `main`
- **Review branch: `brain-v2`**
- Grok-reviewed runtime/test snapshot: `d3fb855910cfc1da80188ae08186e8c3f0504ca3`
- Documentation reconciliation snapshot before this packet refresh: `75271779ccab21411f17288193780203b674acfc`
- Branch tree: https://github.com/RomanStepanov55/Ai_assistantALT/tree/brain-v2
- Runtime and test files are unchanged from the Grok-reviewed snapshot; subsequent commits are documentation-only. The packet itself is updated in the commit following the documentation snapshot above.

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
9. Are there missing adversarial tests beyond the 48 cases in the current contract?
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

The current C05 source audit and contract include findings C05-SRC-15–19 and a 48-case test matrix. In particular:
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

[Open the C05 adversarial test implementation plan](ACA2_C05_TEST_IMPLEMENTATION_PLAN_2026-12-03.md). It maps the contract's 48 cases to proposed pytest modules, fixtures, raw-database mutation tests, crash/multiprocess scenarios and existing test modules to extend. This plan is not implemented; the existing 672-test suite is only the baseline.


## 11. Second CI confirmation

The full suite also passed after the C05 audit/contract updates: [GitHub Actions run 38](https://github.com/RomanStepanov55/Ai_assistantALT/actions/runs/47072915415), commit `89f6827850257126df70198dc23653c424427c68`, **672 passed in 8.09s**. No runtime or test files changed after this passing run; subsequent changes were docs/packet updates.


## 12. Independent review result and reconciliation

Grok's branch-specific review returned **ACCEPT WITH CONDITIONS**. The report did not run pytest; the 672-pass result remains the GitHub Actions run cited above, not a local test execution by the reviewer. The reviewer separated confirmed source findings from potential risks not reproduced end-to-end.

Read the reconciliation: [C05 Grok Review Reconciliation](ACA2_C05_GROK_REVIEW_RECONCILIATION_2026-12-03.md).

The corrected contract now requires a literal proof_version=1 per-owner record with exactly cycle_state and scheduler owners, canonical before/after snapshot digests and revision checks; scopes the outer/inner matrix to kind=ingest_result; rejects APPLIED finalization unless accepted is strict True; keeps external_outcome_status UNKNOWN throughout C05; repeats the snapshot barrier for automatic finalization under BEGIN IMMEDIATE; uses one trusted server-side UTC expiry clock; gives T05 an exact oracle; fixes T08 to DUPLICATE_PREPARE; distinguishes duplicate terminal from terminal-without-prepare in T41; and expands the matrix to T01–T48. Contract §9.1 adds the normative finding-code policy map and canonical request-digest rule. The test plan maps T31–T48 to proposed test modules and source owners. The source audit records SRC-20–23 for reason-string finalization parsing, shared legacy envelope-key namespace, unknown event types under a valid hash chain, and duplicate-terminal classification. All 19 commits after Grok's reviewed runtime/test snapshot contain documentation-only changes; compare confirms no runtime or test files changed. The cited baseline GitHub Actions run 38 is completed with conclusion success on commit `89f6827850257126df70198dc23653c424427c68`. C05 remains design-only and is not frozen. No runtime or C05 test code has changed.

The current review target is this exact branch HEAD. The second Grok follow-up remains ACCEPT WITH CONDITIONS; the seven conditions have been addressed in the proposed contract/test plan, but no implementation or tests have been run. Please re-review the updated contract and test plan, especially §7.2, §8.3, §9.1, §10, §16 and T42–T48. If any later commit is pushed, reviewers must refresh the branch HEAD and compare the relevant runtime/test files before issuing a final verdict.
