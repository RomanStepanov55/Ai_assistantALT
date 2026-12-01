# Result ingestion compensation boundary

Result ingestion now attempts optimistic compensation if the scheduler terminal commit fails after the receipt is recorded. It restores the prior receipt list using the current revision. If compensation also fails, the report explicitly signals integrity review.

This is best-effort compensation, not atomic commit: the components are separate mutable owners, concurrent changes may prevent rollback, and the journal is not automatically written by this ingestion boundary. Use the existing integrity diagnostics after a failure. Tests authored, not run locally.
