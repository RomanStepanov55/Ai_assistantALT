# Coordinator Registry Foundation

- Provides validated declarative coordinator descriptors and a deterministic routing decision.
- Tasks route only to enabled coordinators whose declared capabilities cover every requested capability.
- Selection order: highest integer priority, then coordinator ID for stable tie-breaking.
- No route is explicit; routing does not dispatch, run agent code, or perform external actions.
- This remains a standalone foundation; lifecycle, scheduler, persistence and kernel wiring are not yet integrated.
- Unit tests are authored but not executed in this environment.
