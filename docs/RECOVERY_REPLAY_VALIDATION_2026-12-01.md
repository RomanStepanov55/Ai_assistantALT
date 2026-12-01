# Recovery replay validation hardening

RecoveryManager now validates the cycle identifier, checkpoint envelope and payload, event list/envelope, strictly increasing event sequence numbers, event type allowlist, event payloads, and reconstructed checkpoint after each replayed event. Validation errors are surfaced as ReplayError.

The result includes the anchor and last replayed sequence, and replayed event type summary for auditability.

This remains candidate reconstruction only: no live-state mutation, external work replay, retries, or automatic resume. EXECUTING/RECOVERING candidates still require reconciliation. Tests authored, not run locally.
