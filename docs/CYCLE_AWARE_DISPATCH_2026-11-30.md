# Cycle-aware dispatch foundation

The cycle dispatch facade composes the routing/reservation seam with
CognitiveStateManager. It is intentionally limited to the DELEGATING lifecycle
phase, records successful reservations in state, and uses optimistic revision
checks. If state recording fails after reservation, it attempts to cancel that
reservation. This is best-effort compensation, not a transactional guarantee.

No agent execution, external action, persistence or runtime integration is
performed. Tests are authored but not executed in this environment.
