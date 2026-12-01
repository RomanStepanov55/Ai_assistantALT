# Integrated recovery audit

`brain.recovery_audit.audit_recovery_path` composes four read-only surfaces:
- validated recovery candidate reconstruction through RecoveryManager;
- cycle structural/result integrity diagnostics;
- conservative cycle reconciliation plan;
- journal result-commit sequence inspection.

Any failed audit, unresolved journal commit, integrity issue or candidate marked
as interrupted execution yields a blocker and STOP_AND_HUMAN_REVIEW.

A clear report is **not** permission to resume: it only means the audits returned
without detected issues. The report is informational and does not mutate live
state/scheduler/journal, repair records, retry tasks, replay external work, or
authorize autonomous resume. The candidate reconstruction and live-state audit
are separate views and may differ; operator review remains required before
reconciliation or resume. Tests are authored but not executed in this environment.
