# Task Scheduler foundation (2026-11-30)

- Introduces validated task specs, dependency DAG checks, deterministic ready ordering by priority then ID, capability matching, bounded reservation slots (1–5), explicit assignment/start/finish/cancel state.
- Reservations are idempotency-protected by state (a task is assigned only once); assignment IDs are sequential local identifiers.
- Failed or cancelled dependencies propagate BLOCKED to queued descendants.
- Optional BudgetManager consumption occurs at assignment boundary (one step and one call). Budget failure leaves task unassigned.
- This is scheduling only: no agent invocation, parallel execution, retry, side effect or runtime integration.
- Verification: tests authored and source reread on GitHub; tests not executed locally.
