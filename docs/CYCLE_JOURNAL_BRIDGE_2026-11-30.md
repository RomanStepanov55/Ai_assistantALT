# Cycle Journal Bridge

The explicit bridge provides a narrow caller-facing seam for checkpoints and
journal events: state patches, step-list changes, evidence-ID changes, budget
snapshots, and lifecycle transition intent.

Important: the bridge records events, it does not apply the state mutation.
Callers must keep mutation and event append ordering disciplined. The operations
are not transactional across the state manager and SQLite. A transition record
should be appended immediately before or after the corresponding validated
transition according to the caller's recovery policy; reconciliation is required
if either operation fails. The bridge does not log arbitrary agent output or
sensitive personal data by default.

The recovery manager remains conservative and never reruns external work.
Tests are authored, not run in this environment.
