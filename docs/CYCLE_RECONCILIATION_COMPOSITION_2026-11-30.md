# Cycle reconciliation composition

- Composes the read-only consistency diagnostic with conservative reconciliation planning.
- Returns a compact inspection-required flag, issue count, full diagnostic, plan, and a deterministic recommendation.
- A clean snapshot is labeled `NO_RECONCILIATION_REQUIRED`; a mismatch is labeled `STOP_AND_REVIEW_PLAN`.
- This does not repair, quarantine, retry, execute, resume, or infer external-work outcomes. Plan actions remain classifications for human review.
- Tests authored; not run in this environment.
