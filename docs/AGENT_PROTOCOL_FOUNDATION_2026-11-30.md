# Agent protocol foundation

`brain/agent_protocol.py` adds a registry of declared agent identities/capabilities and deterministic boundary checks for structured AgentResult payloads.

- Registry supports unique identities, enabled/disabled status, capabilities and concurrency metadata.
- Result validator checks expected agent/task IDs, registry consistency, status vocabulary, claim type and failure explanation.
- Failure normalization creates a structured failure result.
- Does not load models, invoke agents, or perform external work.

