# Cognition grounding improvement (2026-11-30)

`brain/cognition.py` previously appended a warning only when personal numerical claims were fully unverified. A partially grounded response could contain a mixture of supported and unsupported numbers without a user-visible warning, even though the `Grounding` metadata marked it partial.

The response now appends a warning listing unsupported numeric tokens for both `partial` and `unverified` outcomes. `tests/test_cognition.py` adds coverage for a response containing one memory-supported number and one unsupported number.

This is heuristic grounding, not semantic fact verification: number-to-source matching can still be imprecise and should not be treated as a full evidence engine. Tests were not executed in this environment.