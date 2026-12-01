# ACA 2.0 Completion Entry Gate

`complete_cycle` requires REFLECTING, a well-formed persisted verification summary, `verification_complete=true`, no unresolved criteria, and a non-empty criteria_results list where every item is met. It checks revision conflicts and optionally uses CycleKernel for journal-aware transition. It refuses to infer success from task execution. This remains a state-summary gate, not independent evidence revalidation. Tests authored, not run locally.
