# Cycle Task Flow

Connects TaskSpec registration during PLANNING, capability-based readiness,
state-aware reservation during DELEGATING, and explicit scheduler start.

- No executor is called. RUNNING indicates an assignment is started and awaits external work.
- State and scheduler writes remain sequential; compensation/transactional guarantees are not claimed.
- Capability readiness is derived from enabled agents when not explicitly supplied.
- Tests authored, not run.
