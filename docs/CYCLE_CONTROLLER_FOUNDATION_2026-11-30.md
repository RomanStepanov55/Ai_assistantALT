# CycleController — initial transition guard

Standalone transition validation using ACA contracts. It does not own or persist runtime state and is not wired into the legacy application.

- Explicit forward transitions prevent arbitrary lifecycle skips.
- WAITING and PAUSED resume through RECOVERING.
- FAILED may enter RECOVERING; CANCELLED and COMPLETED are terminal.
- COMPLETED is allowed only from REFLECTING and requires both caller-supplied success-criteria and verification flags.
- This is a gate, not evidence validation itself: the future CompletionManager must compute these flags from validated criteria/evidence rather than user/model assertions.

Tests cover forward path, skipped stages, pause/wait recovery, failed recovery and terminal immutability. Execution is not confirmed in this session.
