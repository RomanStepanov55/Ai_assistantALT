# Evidence Validator foundation — 2026-11-30

- Introduces deterministic claim-level evidence status aggregation.
- Missing refs become INCONCLUSIVE; claims with no refs are UNVERIFIED.
- CONTRADICTED and EXPIRED refs block a claim; SUPPORTED requires every ref to be SUPPORTED.
- Optional caller-provided clock checks expiry without relying on system time.
- Result summary reports supported, blocked, and unverified counts.
- This is reference/status validation only, not semantic entailment or truth adjudication, and not wired into runtime.
- Unit tests authored; not executed in this environment.
