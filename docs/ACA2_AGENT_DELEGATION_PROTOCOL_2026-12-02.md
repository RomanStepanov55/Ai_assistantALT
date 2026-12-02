# ACA 2.0 — Agent Delegation and Specialist Handoff Protocol

Date: 2026-12-02  
Status: active operating protocol  
Target branch: `brain-v2`

## 1. Purpose

Use external AI tools only when their demonstrated task-specific capability is better than the primary implementation workflow. Delegation is optional and bounded; it must reduce total work rather than transfer repository navigation, integration, or verification to the user.

The primary implementation and integration owner remains the ChatGPT/GitHub workflow. External tools are specialist contributors or reviewers, not authorities over repository state.

## 2. User-reported available tools and suitable assignments

The availability and limits below are reported by the user on 2026-12-02. They are not independently verified plan or model specifications.

| Tool | Suitable work | Handoff constraints |
|---|---|---|
| Manus | 3D character modelling, skeletal rigging, skinning, animation-ready GLB assets | Use only for a concrete 3D deliverable. Supply a bounded visual/technical brief and acceptance checklist. Do not ask it to redesign ACA2 architecture. |
| Genspark | High-quality photographic / photorealistic image assets | Use only when the project actually needs photographs or visual assets. Specify subject, composition, dimensions, licensing/source expectations and prohibited text/logos. |
| Gemini | Long-form reasoning, multimodal inspection, review of supplied source excerpts and design documents | It cannot be relied on to open external links. Supply the relevant source text, exact contracts, question and required output format inline. |
| Grok | Adversarial review of a bounded patch, threat model, edge cases, assumptions and contradictory requirements | Provide a diff or selected files inline. Ask for findings with exact file/line references and reproduction ideas. Treat output as review hypotheses until independently checked. |
| DeepSeek | Potential implementation or code review when the relevant source is supplied directly | User reports that external links do not work reliably. Do not assign repository-wide audits that require browsing GitHub. Do not make the user shuttle large files unnecessarily. |
| Claude | Not currently available to the user | Do not make the workflow depend on Claude. |
| Perplexity | External documentation and research when web access is available | Use for external references, not as the repository source of truth. |
| Qwen / Copilot / other available chat models | Small, isolated second opinions or syntax/API checks when useful | No duplicated whole-repository audits; verify every claim against source and tests. |

Manus and Genspark are specialist asset tools, not default ACA2 coding agents. Their use does not authorize reintroducing a game layer or changing the repository's local-only runtime boundary.

## 3. Delegation decision rule

Delegate only when all are true:

1. The task is clearly within a specialist tool's demonstrated strength.
2. The deliverable can be isolated and reviewed independently.
3. The handoff includes enough context to work without external links if the tool cannot browse.
4. The result has objective acceptance criteria.
5. The expected benefit exceeds the cost of preparing, transferring and reconciling the output.

If these conditions are not met, keep the work in the primary workflow.

## 4. Standard handoff contract

Every delegated task must state:

- exact objective and non-goals;
- supplied files/excerpts and their source commit;
- allowed output files or artifact format;
- prohibited changes and safety constraints;
- acceptance checklist;
- required evidence (screenshots, exported file, diff, test output);
- known uncertainties;
- explicit instruction not to claim tests or validation that were not performed.

One agent owns each implementation artifact. A second agent may review it, but should not independently rewrite the same files.

## 5. Repository integration rules

- All repository changes are integrated on `brain-v2`; never modify `main`.
- External agents do not get to redefine repository rules in `AGENTS.md` or `MODEL.md`.
- Reviewers do not commit directly. The primary workflow checks the output, applies the minimal patch and records provenance.
- No external output is trusted merely because it is detailed or confident.
- No generated code is auto-executed. AST checks are not a sandbox.
- No cloud service or third-party model is added to Alontito's runtime. External models are development-time tools only.
- Private/account data and the user's identity/style are not used in cognitive-development cycles without a clear scope explanation and explicit permission.

## 6. Current assignment decision

The active ACA2 work is repository source inventory, recovery-path reconciliation and Python architecture integration. It is not a 3D asset or photographic asset task. Therefore:

- Manus: no assignment now; reserve for an explicitly scoped rigged-character/animation asset task.
- Genspark: no assignment now; reserve for a defined photographic asset task.
- Gemini: optional review after a compact source map or patch can be supplied inline.
- Grok: preferred optional adversarial reviewer for a concrete recovery/transaction diff, after the source audit identifies the exact risk.
- DeepSeek: no link-dependent assignment. Use only if a small, self-contained implementation/review packet is worth transferring.

The primary workflow continues C00 and C05 directly. No external agent is a blocker.

## 7. Review output format

A useful reviewer response must separate:

1. Confirmed defects supported by the supplied code.
2. Plausible risks requiring reproduction.
3. False positives or concerns already covered by tests.
4. Missing tests, with concrete scenario and expected invariant.
5. Recommendations ranked by severity and minimality.

The primary workflow must independently verify each material finding against the current branch and record whether it was accepted, rejected or deferred.
