# Cycle Kernel Integration Seam

CycleKernel is a deliberately small integration point for state lifecycle,
optional budget accounting snapshot access, and optional journaling.

- It refuses writes after journal degradation.
- Transition intent is appended before state transition; rejected state transitions
  leave an intent in the journal and degrade the kernel. Recovery will validate
  lifecycle events and fail closed on invalid intent.
- After a valid state transition, it refreshes the checkpoint. If checkpointing
  fails, state remains changed, but the kernel reports the failure and degrades.
- It does not execute tasks, orchestrate agents, or claim transactionality.
- Budget is exposed as a snapshot only; consumption enforcement still belongs at
  task/action boundaries.
- Tests are authored, not run locally.
