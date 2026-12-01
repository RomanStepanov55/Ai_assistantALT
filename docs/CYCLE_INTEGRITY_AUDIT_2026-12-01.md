# Unified cycle integrity audit

The unified read-only audit composes structural cycle/scheduler consistency and result receipt/scheduler outcome diagnostics.

It provides:
- both component reports;
- aggregate issue count and codes;
- deterministic stop/review recommendation.

It does not mutate state, scheduler or journal, and does not authorize retries, replay or repair. The current component boundaries remain non-transactional. Tests authored, not run locally.
