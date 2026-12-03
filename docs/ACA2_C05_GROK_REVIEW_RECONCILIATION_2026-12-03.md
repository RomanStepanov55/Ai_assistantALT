# ACA 2.0 — C05 Independent Review Reconciliation

Date: 2026-12-03  
Branch: `brain-v2`  
Status: **CONTRACT REVISION IN PROGRESS — NOT FROZEN; NO RUNTIME IMPLEMENTATION**  
Reviewer: Grok (independent adversarial review supplied by project owner)  
Reviewed target reported by reviewer: `d3fb855910cfc1da80188ae08186e8c3f0504ca3`

## 1. Review verdict

Grok returned **ACCEPT WITH CONDITIONS**. The report states that the review targeted `brain-v2`, that runtime and tests were unchanged relative to the cited baseline snapshot, and that pytest was not run by the reviewer. The reported 672-pass result is therefore GitHub Actions evidence cited by the packet, not a local test execution by Grok.

The review accepts the trust-boundary direction and confirms most source findings, while identifying contract contradictions and missing adversarial cases. This reconciliation accepts the conditions as blocking requirements. It does not claim that every reported source scenario was independently reproduced in this pass.

## 2. Blocking contract corrections

| Review condition | Required contract decision | Status |
|---|---|---|
| Historical strict boolean compensation flag can create false COMPENSATED_ABORT | Standalone boolean is never sufficient. Require versioned per-owner proof bound to outer op_id, task/agent identity, request hash and result digest; legacy true remains UNRESOLVED_ABORT | Added to contract and source-policy audit |
| Outer and inner operation protocols need a complete state-pair policy | Add explicit cross-protocol matrix, including outer ABORTED with missing/PREPARED inner marker; preserve legal outer COMMITTED + accepted=False + proven COMPENSATED_ABORT | Added to contract §8.3 |
| T08 uses the wrong error classification | A new prepare after terminal commit is DUPLICATE_PREPARE (or one explicitly selected canonical terminal-retry code); DUPLICATE_TERMINAL is reserved for duplicate terminal markers | Corrected in contract and test plan |
| Multi-candidate finalization can partially commit before a later failure | T17 now injects failure on the second commit and checks one decide step plus explicit partial outcome | Corrected in contract and test plan |
| Confirm trusts a client write set and omits expiry from stale checks | BEGIN IMMEDIATE; server recomputes write set from stored typed request/policy; expiry is stale; idempotency is cycle-scoped; resulting classification is computed transactionally | Added to contract §10 |
| Operator acknowledgement/evidence attachment can overstate external outcome | ATTACH_EVIDENCE cannot set external_outcome_status=KNOWN; only separate policy-approved independent verifier may do so | Added to contract |
| ready_for_operator_review is ambiguous | It is display/compatibility only, true only for complete CLEAN_BOOKKEEPING; never resume authorization | Added to contract §19 |
| Inspection read-only rule appears to conflict with automatic finalization | Explicitly separate policy-gated bookkeeping finalization from inspection and operator-confirmed mutation | Clarified in contract |

## 3. Additional test cases

The acceptance matrix is extended from T01–T30 to T01–T41. New cases cover:
- T31 historical boolean-only compensation marker;
- T32 op_id/task_id key collision across envelope families;
- T33 reason-string substring spoofing for needs_reconciliation/compensation;
- T34 unknown event type with valid hash chain;
- T35 evidence recorded_seq pointing to the wrong event despite valid row-local checksum;
- T36 proposal expiry boundary;
- T37 client write-set tampering;
- T38 idempotency-key reuse across cycles;
- T39 outer ABORTED with absent/PREPARED inner marker after abort-marker append failure;
- T40 close/reopen and scheduler reconstruction after mutation-then-raise, proving reconstruction is not compensation evidence; T41 distinguishes duplicate terminal markers from terminal-without-prepare and requires consistent inspector codes.

T25/T30 must also include database reopen and reconstruction. The test implementation plan requires real temporary SQLite for persistence/recovery claims and zero worker/tool/network callbacks.

## 4. Source findings and confidence discipline

Grok's source classifications are accepted as the current independent review record:
- SRC-01–13 and SRC-15–17 were classified as confirmed source defects;
- SRC-14 was classified as not a defect;
- SRC-15's compensation predicate was confirmed, while the specific post-mutation scheduler-terminal outcome remains a potential risk without injected failure after the mutation point;
- SRC-18 was classified as structurally confirmed, while a false CLEAN after restart remains an unproven end-to-end risk;
- SRC-19 is a contract correction (historical boolean is not per-owner proof), while SRC-20–23 are additional source-level findings recorded during reconciliation, including reason-string finalization parsing, shared legacy envelope-key namespace, unknown event types under a valid hash chain, and the unreachable duplicate-terminal classification branch.

No potential risk is promoted to a reproduced defect merely because the contract adds a test. No test is described as passing until implemented and run. The existing 672-test suite remains a baseline, not coverage of C05 T01–T40.

## 5. Remaining verification before contract freeze

1. Re-read all changed contract sections and verify no stale standalone-boolean language remains in the contract, audit, test plan or review packet.
2. Resolve the exact canonical error code for prepare-after-terminal and apply it consistently across both inspectors/adapters.
3. Validate every cell in the outer × inner protocol matrix against actual `_run` and `ingest_result` transaction ordering; ambiguous cells remain REVIEW_REQUIRED/RECOVERY_REFUSED.
4. Verify proposal expiry semantics use one trusted clock source and that confirmation computes the write set and post-state classification inside the same transaction.
5. Verify the evidence attachment policy cannot promote external outcome without a separate independent verifier.
6. Verify all T01–T40 have fixtures, expected findings, persistence boundaries and zero-replay assertions.
7. Perform a second source-level pass over SRC-15–18 and the legacy shared-key collision before implementation.
8. Update the external review packet to the exact final commit SHA after all documentation writes.

## 6. Implementation gate

C05 remains **design-only**. Do not modify runtime or test code until:
- the contract has no unresolved contradiction;
- the finding-code-to-resolution map is complete;
- all 40 cases have a concrete fixture and expected fail-closed result;
- independent review has assessed the corrected contract/test plan;
- the owner approves any genuinely ambiguous policy decision.

All work remains on `brain-v2`. The `main` branch is untouched.
