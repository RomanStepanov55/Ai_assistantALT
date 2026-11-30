# Recovery & replay foundation

- Recovery begins from a validated, hash-anchored checkpoint and verifies the event journal.
- Only a whitelist of state-only event types is replayed. Unknown events fail closed.
- Replay never reruns external operations, tool calls, or executor work.
- Restored EXECUTING/RECOVERING cycles require reconciliation before retries.
- Checkpoint/event schema validation is explicit; this module is a standalone foundation, not runtime integration.
- Tests were authored but not executed in this environment.
