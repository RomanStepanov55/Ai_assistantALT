# ACA BudgetManager foundation

Local, dependency-free budget accounting. Limits cover step count, retries, calls and token consumption. Consumption is atomic: an overrun rejects the entire update. Snapshots can be restored with validation.

This is a counter, not yet an executor-wide enforcement guarantee. Until every executor/action boundary uses it, actual resource ceilings are not claimed. A wall-clock deadline, cancellation propagation, memory budget and concurrency enforcement remain future work.
