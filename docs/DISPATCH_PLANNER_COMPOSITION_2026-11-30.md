# Dispatch Planner Composition

The planner composes the declarative CoordinatorRegistry, AgentRegistry and AgentScheduler.
It resolves a coordinator route, deterministically selects the lexicographically first enabled
agent whose capabilities cover the task requirements, and asks the scheduler to reserve the task.

Scheduler is authoritative for dependency state, active slots and budgets. Rejections are reported
as explicit plans with no assignment; execution remains out of scope. This seam currently does not
enforce coordinator-to-agent membership (coordinators describe routing domains, not agent rosters),
agent concurrency metadata, persistence or lifecycle transitions. Tests are authored, not executed.
