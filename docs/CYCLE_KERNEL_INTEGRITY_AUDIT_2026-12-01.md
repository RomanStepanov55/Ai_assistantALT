# CycleKernel integrity-audit integration

CycleKernel now exposes audit_integrity(scheduler_snapshot), a read-only facade over the unified structural and receipt diagnostics.

It returns the report and performs no repair, retry, scheduler mutation or lifecycle transition. Caller must supply the scheduler snapshot. This is composition, not transactional consistency or runtime executor integration.
