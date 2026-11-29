# Generated-tool execution guard (2026-11-30)

## Change
Generated Python skills/tools are now inert in the development branch `brain-v2`:
- `brain/skill_synthesis.py`: synthesis refuses execution; legacy generated modules are not auto-loaded; loader and smoke-test entry points refuse execution.
- `brain/opus_local_core.py`: Omni generated-tool creation and legacy auto-loading are disabled.
- `tests/test_skill_synthesis.py`: expectations changed to assert refusal and inert legacy modules.

## Rationale
The existing AST validator is a policy preflight, not a Python sandbox. In-process execution, including a timed daemon thread, cannot safely isolate side effects or forcibly terminate arbitrary code. This interim fail-closed change reduces risk while preserving ordinary cognition/autonomy work.

## Verification limits
Changes were committed via GitHub contents API and should be re-read for verification. The full pytest suite was not run in this environment. A real isolated worker still needs to be designed, implemented and tested locally: disposable workspace, narrow serialized IPC, process termination/resource caps, and platform-specific restrictions. This guard is not a complete sandbox.
