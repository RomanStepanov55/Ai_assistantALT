# Self-development security audit — 2026-11-30

## Scope
Reviewed `brain/skill_synthesis.py` and `tests/test_skill_synthesis.py` on `brain-v2`. This is a source review only; the full local test suite was not executed in this connector session.

## Findings

### S1 — AST validation is not a security sandbox (high priority)
Generated tool modules are imported and run in the agent process after AST validation. The validator rejects selected import names and call names, but Python introspection, dynamic attribute chains, class hooks, and other language features are not reliably constrained by such a blacklist. A smoke-test thread timeout also cannot forcibly terminate the thread or undo side effects.

**Recommendation:** treat generated code as untrusted. Do not execute it in-process. Use a separate worker process with a narrowly defined IPC contract, OS-level restrictions where available, a disposable working directory, resource/time limits, and no credentials/network access. If these isolation guarantees are unavailable, disable execution/registration of synthesized code and keep it as a reviewed proposal.

### S2 — Smoke-test timeout is advisory, not cancellation
`thread.join(timeout)` reports a hung worker but does not stop it. A timeout path can leave a daemon thread running.

**Recommendation:** move smoke execution to a subprocess and terminate the process on timeout; do not rely on threads for hostile-code cancellation.

### S3 — Existing allowed imports are not uniformly pure
The import whitelist includes modules with runtime behavior or access to environment/time state (for example `time` and `random`). This is not equivalent to a pure, deterministic computation policy.

**Recommendation:** minimize the allowlist and document module-by-module reasons; add deterministic input/output checks and resource limits.

### S4 — AST gate checks a narrow surface
The validator currently checks imports, selected call names, and a top-level `run` function. It does not enforce a constrained syntax or capability model.

**Recommendation:** use validation as a preflight policy check only, not as the security boundary. A sandbox is the boundary.

## Safe interim policy
- Generated modules remain untrusted and must not run inside the agent's main process.
- Avoid auto-registration until isolated execution is available and tests prove that the worker can be terminated and its permissions constrained.
- Keep provenance, explicit test results, and rollback metadata.
- No self-generated skill may access user files, secrets, network, processes, or machine-control APIs by default.

## Verification status
- Source inspection: completed for the validator, synthesis, loading, smoke-test, and current validator tests.
- Runtime adversarial testing: not performed.
- Full project tests: not executed in this connector session.
