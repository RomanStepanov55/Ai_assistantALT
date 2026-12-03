# ACA 2.0 — Recovery Source Packet for Independent Review

**Purpose:** supply the actual branch-specific source and existing design baseline for an external adversarial review. This is a source packet, not an assertion that C00 is closed or that recovery is safe.

## 0. Exact repository target

- Repository: https://github.com/RomanStepanov55/Ai_assistantALT
- Target branch: `brain-v2`
- Target commit when this packet was assembled: `01aa2b4a33388bf3fc0d08517051027c46127d79`
- Branch-specific tree: https://github.com/RomanStepanov55/Ai_assistantALT/tree/brain-v2
- Important: repository default branch is `main`; ACA 2.0 recovery sources under review are on `brain-v2`. A search limited to the default branch will not find the relevant ACA 2.0 files. Open the branch-specific links below.
- The source paths below were fetched from `brain-v2`; no source/runtime files were changed in the audit pass.

## 1. Required reading order

1. [Mission 5 operator reconciliation design](ACA2_MISSION_5_OPERATOR_RECONCILIATION_DESIGN_2026-12-02.md) — current design baseline, not implementation.
2. [C00 source audit working report](ACA2_C00_SOURCE_AUDIT_WORKING_REPORT_2026-12-02.md) — confirmed observations, limitations and open findings.
3. [Master development roadmap](ACA2_MASTER_DEVELOPMENT_ROADMAP_2026-12-02.md) — cycle ordering and hard constraints.
4. Actual source files listed below. Treat source as authoritative over prose if they differ.

## 2. Source map

| Area | Source on `brain-v2` | What to inspect |
|---|---|---|
| Legacy recovery reader | [brain/recovery_manager.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/recovery_manager.py#L1) | Replay allowlist, envelope handling, open-operation accounting, compensation handling |
| Integrated audit composition | [brain/recovery_audit.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/recovery_audit.py#L1) | Default recovery reader and composed integrity layers |
| Current recovery authority candidate | [brain/cycle_runtime.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/cycle_runtime.py#L956) | Runtime checkpoint read, operation verification, classification, evidence validation, finalization and protocol steps |
| Durable store | [brain/local_event_store.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/brain/local_event_store.py#L1) | Event chain, legacy/runtime checkpoints, operation rows, request hash, evidence rows, transactions |
| Operation/journal verifier | [brain/journal_integrity.py](../blob/brain/journal_integrity.py#L1) | Operation marker reconciliation and result-commit envelope semantics |
| Second result-commit inspector | [brain/journal_commit_inspector.py](../blob/brain/journal_commit_inspector.py#L1) | Pending/terminal/retry semantics |
| Result ingestion boundary | [brain/result_ingestion.py](../blob/brain/result_ingestion.py#L1) | Receipt write, scheduler update, compensation and marker payload |
| Evidence policy/store | [brain/evidence_store.py](../blob/brain/evidence_store.py#L1) | Evidence identity and allowed status transitions |
| Runtime evidence reconciliation | [brain/runtime_reconciliation.py](../blob/brain/runtime_reconciliation.py#L1) | Checkpoint-vs-row evidence view, evidence findings, state/scheduler reconciliation |
| Recovery protocol vocabulary | [brain/recovery_protocol.py](../blob/brain/recovery_protocol.py#L1) | Ordered step names and classification |
| Result receipt/scheduler inspection | [brain/result_commit_inspector.py](../blob/brain/result_commit_inspector.py#L1) | Receipt status classification and owner alignment |

## 3. Test map

| Test file | What it currently demonstrates | Important limitation |
|---|---|---|
| [tests/test_recovery_audit.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_recovery_audit.py) | Read-only audit composition, blocker behavior, unchanged input snapshots | Uses FakeStore/FakeManager; no operation table or evidence journal integrity |
| [tests/test_recovery_manager.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_recovery_manager.py) | Legacy replay allowlist, unknown-event refusal, interrupted-state handling | Does not test false/missing/malformed compensation flags |
| [tests/test_journal_commit_inspector.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_journal_commit_inspector.py) | Pending, committed terminal, terminal without prepare | No abort/retry parity test |
| [tests/test_result_ingestion_compensation.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_result_ingestion_compensation.py) | Receipt rollback success and explicit rollback failure at ingestion boundary | These tests call ingestion without a journal bridge; they do not prove downstream interpretation of the compensation marker |
| [tests/test_runtime_faults.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_runtime_faults.py) | Several transaction boundary failures, result envelope closure, no external replay in recovery | Not a substitute for row/journal tampering or cross-inspector parity |
| [tests/test_runtime_adversarial.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_runtime_adversarial.py) | Adversarial runtime and operation/evidence scenarios, including retry-after-abort through the operation verifier | Verify parity with the separate result-commit inspector and legacy reader |
| [tests/test_local_event_store.py](https://github.com/RomanStepanov55/Ai_assistantALT/blob/brain-v2/tests/test_local_event_store.py) | Event-chain/checkpoint storage and validation | Two test methods are nested under a module-level `if __name__ == "__main__"` guard and are not defined during pytest import, as documented in C00 |

## 4. Source-confirmed observations requiring adversarial review

These are source-level findings, not claims that a live exploit was executed.

### 4.1 Recovery readers are split

- `RecoveryManager.recover()` loads the legacy `checkpoints` table and replays a local-state allowlist.
- `CycleRuntime.recover()` loads `runtime_checkpoints`, calls `verify_operation_journal()`, validates durable evidence and reconstructs runtime owners.
- `recovery_audit.audit_recovery_path()` defaults to `RecoveryManager()`, then runs `inspect_journal_result_commits()` and cycle/scheduler snapshot checks. It does not compose `verify_operation_journal()` or a journal-to-evidence-row verifier.
- Existing production entrypoint audit found the live Terminal and Pult request paths use legacy `Agent.answer()` / `CognitiveCore`; the inspected live app paths do not instantiate either recovery service. Recovery integration is therefore not equivalent to a live application recovery hook.

### 4.2 Result-commit abort semantics disagree

- `RecoveryManager` closes an open result-commit attempt on any `result_commit_aborted`, without checking `compensation_succeeded`.
- `journal_integrity._envelope_issues()` also closes any abort and allows another prepare after abort.
- `journal_commit_inspector.inspect_journal_result_commits()` treats every terminal marker, including abort, as permanently terminal and rejects a later prepare.
- Neither inspector requires the compensation flag to be the strict boolean `True`.
- `result_ingestion.py` emits the flag using a string-membership expression based on the human-readable reason. The intended current values map to true/false, but the machine fact is coupled to wording.

Required parity contract: only strict `compensation_succeeded is True` can close an aborted attempt as compensated and permit a retry under policy. False, missing, null, string, or malformed values stay unresolved. A committed result remains terminal.

### 4.3 Operation row is not fully bound to journal payload

`verify_operation_journal()` checks marker presence/count and recorded sequence positions. It does not recompute `request_hash(kind, request)`, compare the prepare marker's `kind/request_hash` with the row, or compare later marker kinds with the row. The event chain authenticates event content but does not bind independently mutable operation-row columns to that content.

### 4.4 Evidence row is not fully bound to journal history

Evidence writes pair row updates and `evidence_recorded/evidence_updated` markers in one SQLite transaction. `load_evidence()` validates strict JSON, identity and the checksum stored beside the row. It does not replay the marker chain and compare initial/final checksum and status with the row.

### 4.5 Checkpoint readers do not cross-validate

The current runtime writer atomically writes evidence rows/markers, the legacy checkpoint and runtime checkpoint in one SQLite transaction by default. However, the two readers independently load different checkpoint tables and do not compare payload/anchor parity when both exist. This is a migration/dual-authority concern, not evidence that the current normal writer routinely creates partial rows.

### 4.6 Runtime recovery has a protocol-step cardinality issue

The protocol declares `decide` exactly once. `CycleRuntime.recover()` emits a `decide/FINALIZED` step inside the finalization-candidate loop, so two or more candidates can yield duplicate `decide` steps. Existing tests cover one candidate, not multiple candidates.

## 5. Confirmed positive properties (do not overstate them)

- Operation marker and operation-row transitions are paired transactionally.
- Evidence markers and evidence rows are paired transactionally.
- Runtime checkpoint, legacy checkpoint, and evidence writes are paired transactionally by the current default writer.
- SQLite is configured for WAL and `synchronous=FULL`; the source explicitly does not claim hardware/power-loss guarantees.
- Legacy recovery replays only its explicit local-state allowlist. Unknown event types fail closed; the inspected reader does not invoke workers, tools, network actions, or external effects.
- Current runtime recovery does not replay external work. It may finalize an already-APPLIED operation as bookkeeping when its checks pass; this is not evidence that an external action occurred.
- A result receipt and scheduler terminal status represent execution bookkeeping, not truth of the claims inside the result.

## 6. Required review questions

1. Does one canonical validator cover operation rows, operation markers, result-commit envelopes, evidence journal history, checkpoint identity/anchor, and cross-owner state?
2. Can any reader return a clean/ready candidate while a false/missing/malformed compensation outcome is present?
3. Are abort/retry rules identical across every inspector and recovery entry point?
4. Can a modified operation request/kind/result be accepted when journal markers remain unchanged?
5. Can a modified evidence payload plus matching row checksum be accepted when the journal remains unchanged?
6. Can legacy and runtime checkpoint readers produce different candidates from the same database?
7. Can malformed serialized values escape as exceptions rather than typed fail-closed findings?
8. Can more than one finalization candidate violate the one-step protocol contract?
9. Does any recovery path execute or retry external work, or infer external success from bookkeeping?
10. Which claims are actually proven by existing tests, and which remain untested?

## 7. Required reviewer output

For each finding, label it one of:
- **CONFIRMED SOURCE DEFECT** — cite file and exact lines.
- **TEST GAP** — source behavior may be valid, but no test proves the invariant.
- **POTENTIAL RISK** — plausible but not established from the inspected code.
- **NOT A DEFECT** — explain why, with source evidence.

Do not claim a runtime exploit unless an executable reproduction was actually performed. Do not treat missing access to the default branch as proof that branch-specific source is absent. Do not invent APIs, classes, test outcomes, or dependencies.

## 8. Execution and status boundary

- No runtime implementation was changed while assembling this packet.
- No tests were run by ChatGPT in this audit pass.
- C00 remains PARTIAL until repository-wide caller inventory and reproducible test execution are established.
- The Mission 5 document is a design baseline; the source packet does not turn it into implemented behavior.
- Do not approve recovery safety based on this packet alone.


## 9. Static caller inventory update

The branch-specific scan covers all 157 Python files at the target revision (84 production/source files and 73 test files). Direct production references to the audited recovery/checkpoint/evidence symbols are limited to `brain/cycle_runtime.py`, `brain/journal_integrity.py`, `brain/local_event_store.py`, `brain/recovery_audit.py`, `brain/recovery_manager.py`, `brain/recovery_protocol.py`, and `brain/runtime_reconciliation.py`. No other production Python file matched. Terminal/Pult live entrypoints were included and contain no direct construction/call of either recovery service.

Test-side references are in the runtime harness/child processes and the recovery, checkpoint, journal, durability, and reconciliation test modules. This is a static symbol scan, not proof against dynamic dispatch or non-Python callers.

C00 remains PARTIAL / TEST BASELINE BLOCKED: the source inventory is now complete for the scanned Python symbols, but ChatGPT has not run the suite in a reproducible checkout. No runtime/test code was changed.


## 10. Test environment update after packet assembly

The repository now includes `requirements-dev.txt` and `.github/workflows/aca2-tests.yml` on `brain-v2`. The workflow runs `python -m pytest tests/ -x -q` only for pushes/PRs targeting `brain-v2`; it does not deploy or touch `main`. Two event-cursor tests formerly nested below the script guard in `tests/test_local_event_store.py` are now discoverable by pytest.

The external reviewer should use the current branch head, not the earlier packet assembly commit. At the time of this update, GitHub Actions run 3 was still in progress at `5d4c68ab6e40c1c60f0a437ac1f1297fcb115f09`. No test pass is claimed until the run completes.


## 11. C00 status correction and test evidence

C00 is now **COMPLETE as an audit/baseline cycle**. GitHub Actions run 3 passed the full prescribed suite on commit `5d4c68ab6e40c1c60f0a437ac1f1297fcb115f09`: `python -m pytest tests/ -x -q`, Python 3.12.16, pytest 9.2.0, **672 passed in 13.65s**. See [run 3](https://github.com/RomanStepanov55/Ai_assistantALT/actions/runs/47071511638).

The source inventory covers 157 Python files (84 non-test, 73 test). The two event-cursor tests formerly nested below the script guard are now collected. Later changes after the passing run affected only README/docs, not runtime or test code.

C00 closure does not resolve the source-level findings in sections 3N–3R; those are explicitly handed into C05. No runtime implementation was changed in C00; one test file was corrected for collection.


## 12. C05 audit and contract

The current branch now includes:
- [C05 source/policy audit](ACA2_C05_SOURCE_POLICY_AUDIT_2026-12-03.md)
- [C05 recovery integrity contract](ACA2_C05_RECOVERY_INTEGRITY_CONTRACT_2026-12-03.md)

These are design/audit documents only. No C05 runtime implementation has been made. Review the exact `brain-v2` branch and both documents together; the default `main` branch does not contain this ACA 2.0 development work.


## 13. C05 external review packet

[Open the C05 external review packet](ACA2_C05_EXTERNAL_REVIEW_PACKET_2026-12-03.md). It targets the public `brain-v2` branch explicitly (not default `main`) and links the current source, audit, contract, tests and verified CI run.
