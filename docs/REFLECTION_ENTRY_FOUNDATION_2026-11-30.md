# Reflection Entry Foundation

The reflection entry seam composes criteria verification and a controlled lifecycle
transition from VERIFYING to REFLECTING. It persists a compact verification summary
inside cycle state: overall outcome, unresolved criterion IDs, criterion reasons,
and supported evidence refs.

It deliberately does not mark the cycle COMPLETED, change evidence status, run
external tasks, or declare unsupported criteria successful. REFLECTING-to-COMPLETED
remains governed by the CycleController and requires explicit success and verification
flags. State update and transition are sequential (revision guarded), not transactional.

Tests are authored but not executed in this environment.
