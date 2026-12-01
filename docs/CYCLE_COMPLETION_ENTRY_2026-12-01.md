# ACA 2.0 Completion Entry Gate

`complete_cycle` requires REFLECTING, a well-formed persisted verification summary, `verification_complete=true`, no unresolved criteria, and a non-empty criteria_results list where every item is met. It checks revision conflicts and optionally uses CycleKernel for journal-aware transition. It refuses to infer success from task execution. This remains a state-summary gate, not independent evidence revalidation. Tests authored, not run locally.

 
## Fail-closed summary schema hardening (2026-12-01)

Completion entry now requires unique non-empty criterion IDs, non-empty rationale strings, and a list of non-empty evidence-reference strings for each met criterion. Malformed or duplicate records refuse completion. This is structural validation only; the summary remains trusted and evidence is not re-evaluated at this boundary. Tests authored, not run locally.
