# Result ingestion compensation boundary

Result ingestion now attempts optimistic compensation if the scheduler terminal commit fails after the receipt is recorded. It restores the prior receipt list using the current revision. If compensation also fails, the report explicitly signals integrity review.

This is best-effort compensation, not atomic commit: the components are separate mutable owners, concurrent changes may prevent rollback, and the journal is not automatically written by this ingestion boundary. Use the existing integrity diagnostics after a failure. Tests authored, not run locally.


## Dispatch status synchronization

On accepted result ingestion, the cycle-state dispatch assignment is synchronized to the scheduler terminal outcome (SUCCEEDED/FAILED) in the same optimistic state patch as the result receipt. If scheduler terminalization fails, best-effort compensation restores both prior state fields. This still does not create an atomic cross-component transaction; reconciliation remains necessary if compensation fails.
