# Local Event Store Foundation — 2026-11-30

- Added explicitly-path-selected SQLite event journal and checkpoint table.
- Events have monotonic sequence numbers and SHA-256 chain links; verification detects sequence/link/hash changes.
- Checkpoints anchor to the latest event for their cycle (or a genesis anchor when no event exists); loading checks that anchor.
- Uses SQLite transactions and WAL mode. It is local-only and does not create an implicit data path.
- The journal is append-oriented by API; the implementation is not tamper-proof against an actor with database write access or a compromised host.
- No event replay into application state yet; checkpoint payload validation/migrations and concurrency strategy remain integration work.
- Tests authored, not executed.
