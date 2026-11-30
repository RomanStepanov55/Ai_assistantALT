# EvidenceStore foundation — 2026-11-30

Standalone in-memory registry for typed EvidenceRecord objects.

- Unique evidence IDs by default; explicit replacement only.
- Evidence-status updates and filtering.
- Reference existence validation.
- Defensive copies at read/write boundaries.
- Validated snapshot round-trip.

This store does not decide whether a claim is true and is not wired to runtime or disk yet. Tests have not been executed in this environment.
