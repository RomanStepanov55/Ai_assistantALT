# ACA 2.0 — pre-repository phase history and design record

**Purpose:** carry forward decisions made during the architecture/interview phases before direct repository development was available. This is a reconstruction from retained conversation summaries, not a verbatim transcript; it distinguishes decisions from unfinished implementation.

## Vision and scope
- ACA 2.0 is a self-directed, broadly capable cognitive agent with an evolving brain, autonomous task cycles, memory, reasoning, perception, research and controlled self-development.
- It is a distinct cognitive architecture, not merely an LLM wrapper. Long-term ambition is broad assistance, but development remains incremental, measurable and bounded.
- Local/offline-first constraints in the repository remain authoritative: no cloud runtime services or third-party runtime models. The teacher model may be used only in the defined training/evaluation pathway.
- The removed game/Roblox domain must not return.

## Interview record (preserved summaries)
- **Vision / purpose:** an autonomous agent with self-control and a developing brain, capable of helping across many kinds of tasks and understanding. Aspirational aim: eventually replace the need for many separate AI tools.
- **Autonomy:** autonomy and self-development should not require constant user involvement; user intervention is reserved for genuinely critical, unresolved situations. Routine cycles may independently plan, test and refine within budgets and policy.
- **Iterative cognition:** request understanding is not one-pass. The cycle repeatedly revisits understanding, reasoning, research/evidence gathering, verification and reflection as new context or contradictions emerge.
- **Task execution:** work is decomposed into interconnected cycles rather than a linear checklist; cycle completion is judged against the original goal and success criteria.
- **Second brain:** memory should be actively organized and resurfaced, with an interactive knowledge graph linking projects, people, notes, ideas, facts, sources, goals and tasks. Links carry provenance and conflict information; exploration/search/filtering is required, not just a decorative graph.
- **Memory/context:** distinct working, episodic, semantic, procedural, self and active-topic layers; topic relevance/expiry prevents unrelated tasks contaminating context.
- **Multi-agent:** hierarchical supervision/coordinators and role agents are planned, but multiple agents using the same model are not treated as independent evidence.
- **Evidence:** evidence provenance and uncertainty are explicit; claims may be supported, contradicted, inconclusive, unverified or expired. Memory summaries do not replace evidence.
- **Learning:** candidate change → isolated experiment → baseline comparison → regression/security gates → versioned promotion → rollback. No in-process execution of generated code.
- **User-data permissions:** account/private data and identity/style imitation are treated as user data. Before using them in task or development cycles, explain scope and obtain the applicable permission/confirmation.
- **Resource control:** adapt effort and concurrency to task complexity, but keep hard limits on time, retries, model calls/tokens, concurrency and memory; checkpoints and cancellation/recovery are required.

## Architecture decisions
1. Hierarchical Supervisor / coordinators / role agents.
2. Independent kernel contracts and explicit ownership of mutable state.
3. Auto effort modes and adaptive concurrency within limits.
4. Evidence-aware, multimodal perception; provenance, uncertainty and validation.
5. Active-topic memory, layered memory and provenance-aware Knowledge Graph.
6. Controlled learning with baseline, promotion gates and rollback.
7. Adapter-based legacy migration, not a wholesale rewrite.

## Legacy migration ledger
- **Preserve/transform:** legacy experience and memory only through migration adapters with provenance and validation; retain original records and conflict history.
- **Rework:** task planner and neuro-lab experimentation under bounded, isolated architecture.
- **Adapter candidate:** legacy learning engine; legacy memory needs a migration adapter.
- **Quarantine/rework:** legacy self-development and generated skill/tool execution; keep generated code inert until a secure isolated execution design is proven.
- **Not ACA kernel:** legacy mind/decision-maker components and PC action/UI integrations; these remain app-layer/adapter concerns.
- **Reject:** removed game automation and game-specific mechanisms.

## Phases and status at repository-access handoff
- **Pre-phase / design:** interviews and architecture direction retained here; reconstructed summary only.
- **Phase 0 — inventory and baseline:** OPEN. Full source/dependency/state-owner/capability audit and reproducible test baseline remain incomplete.
- **Phase 1 — contracts:** foundational standalone contracts now started in `brain/contracts.py`; integration is not yet done.
- **Phase 2 — lifecycle:** pending implementation/testing beyond this archival record.
- **Phases 3–7:** routing/context, bounded scheduling, evidence/perception, controlled learning, graph explorer/observability remain planned.

## Verified repository work already recorded on branch brain-v2
- security audit and guard that disables generated-skill execution/loading;
- cognition grounding warning and tests;
- autonomy/task-planner audit;
- migration blueprint;
- TaskPlanner reward/success metrics and cautious lesson reuse;
- standalone versioned contracts and contract tests.
These are branch changes, not claims that the whole ACA kernel is operational. Test execution was not independently confirmed in the development session.

## Accuracy note
This file is a continuity ledger, not proof of implementation or a verbatim interview archive. Decisions marked above are carried forward from retained context; phase completion requires source review and tests.
