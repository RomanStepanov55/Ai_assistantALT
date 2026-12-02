# ACA 2.0 - durability, recovery and transactional consistency (Mission 4)

Date: 2026-12-02
Branch: `aca2-runtime` (worktree `%TEMP%\opencode\aca2-runtime`)
Remote tracking branch: `origin/brain-v2`
Starting commit: `e4331ef` (`origin/brain-v2` and `HEAD` were equal and the tree was clean)
Code and tests: `94e5bc8`, `bcd6cfb`, `d9bc433`, `4708008`
Documentation commit: the final commit of this mission; its hash is reported in the
session record rather than guessed here.

Baseline suite: 633 passed (recorded by the Mission 3 document and re-confirmed by a
clean run before this mission's changes). Final suite: **670 passed**.

## Scope

Mission 4 targets the durability defects left open by the reliability lab:

| ID | Item | Status after this mission |
| --- | --- | --- |
| O2 | No distributed atomicity / owners are in-memory | Narrowed: one database, one host, N connections/processes is now a tested configuration. Multi-host atomicity is still not claimed. |
| O3 | Evidence lives only in the checkpoint snapshot | Fixed at the runtime boundary: evidence has durable rows and its own journal markers. Direct in-memory mutation is still not durable. |
| O4 | No mutating operator command | Unchanged (out of scope; recovery remains the only writer). |
| O5 | Recovery trusts the checkpoint without cross-checking the journal | Fixed: operations are verified against the journal before finalization. |
| O6 | No multi-process runtime test | Fixed: real processes exercise compare-and-swap and abrupt death. |
| O7 | Caller-reported budget | Unchanged (out of scope). |
| O8 | Fault injection is mostly in-process | Fixed for process death: `os._exit` and OS kill at eight boundaries, plus a killed open transaction. Power loss is still untested. |

## Defects reproduced on `e4331ef`

The reproductions below were run against a detached worktree at `e4331ef`, not against
the fixed tree. Output is quoted verbatim from the run.

### R1 - a second writer silently overwrites an acknowledged checkpoint

```
both read the same base: True
second writer was ACCEPTED (no conflict)
final goal: writer-b revision: 3
writer-a acknowledged revision 2, durable revision is 3 -> acknowledged write was lost
has generation token: False
```

`save_runtime_checkpoint` had no precondition. Two connections that both read revision
2 could both write; the loser's write was acknowledged and then silently replaced. The
same hole existed across processes.

### R2 - evidence is not durable at all

```
evidence in memory: True
evidence rows table exists: False
checkpoint extras evidence: {}
-> after a process loss the accepted evidence is gone
```

An `EvidenceRecord` accepted by the live store between checkpoints left no row anywhere.
Recovery could only reconstruct evidence that happened to be inside the last checkpoint
snapshot. There was no provenance chain and no way to distinguish "never recorded" from
"recorded and lost".

### R3 - orphan journal markers are invisible

```
restored: True needs_reconciliation: False
reasons: ()
-> the orphan prepare/commit intent left by a crashed writer is accepted
```

Recovery read the `operations` table only. A `operation_prepared`/`operation_committed`
marker with no row was ignored, so a crashed writer's dangling intent disappeared from
the recovery report.

### R4 - a hand-written operation row is trusted as committed work

```
restored: True needs_reconciliation: True
committed contains op-fake: True
-> a hand-written operation row is treated as committed work
```

The row was flagged for an unrelated revision reason but was still counted as committed.
No code compared the row with the journal, so a row and its markers could disagree
without a specific finding.

### F5 - checkpoint, journal and evidence were written in separate transactions

Confirmed by inspection of `_persist_snapshot` on `e4331ef`: `journal.checkpoint(...)`
(writing the per-cycle anchor) ran first, then `save_runtime_checkpoint(...)` wrote the
runtime checkpoint and the evidence snapshot. A crash between them left the anchor and
the checkpoint describing different journal positions; a crash during the second call
could leave the snapshot claiming evidence the store never received.

### F6 - evidence status could be rewritten

Two existing adversarial expectations failed against the first iteration of the durable
evidence work: an `EXPIRED` record could be moved back to `SUPPORTED`, and a
`CONTRADICTED` record could be silently upgraded. Both erase a known invalidation, so
the implementation now enforces an explicit transition table.

## What changed

### Durable store (`brain/local_event_store.py`)

- `evidence_records` table keyed `(cycle_id, evidence_id)` with a per-row checksum and
  the journal sequence that recorded it.
- `save_evidence` / `load_evidence`; equal content is idempotent, a real change is
  journaled as `evidence_updated` with `previous_checksum`, `status_from` and
  `status_to`. Status changes are validated against the same transition table as the
  in-memory store. Evidence never overwrites silently.
- `runtime_checkpoints.generation` (added in place for older databases) and
  `checkpoint_generation()`.
- `save_runtime_checkpoint(..., evidence=None, expected_generation=None,
  expect_absent=False)` performs one `BEGIN IMMEDIATE` transaction: evidence markers,
  evidence rows, the legacy anchor, the legacy `checkpoints` row and the runtime
  checkpoint. The generation is incremented only inside that transaction.
- `CheckpointConflict` is raised when the precondition fails; nothing is written.
- Stored payloads are decoded with a duplicate-key-rejecting JSON hook
  (`_loads_strict`), so a tampered payload cannot hide behind `json.loads`' last-key
  wins.
- WAL remains, but `synchronous=FULL` replaces the default `NORMAL`. This removes the
  "acknowledged before fsync" window at the SQLite level. It is a configuration
  hardening, not a proof of power-loss safety.

### Evidence policy (`brain/evidence_store.py`)

- `EvidenceStatusError` and `allowed_status_transition`.
- `EXPIRED` is terminal; `CONTRADICTED` cannot become `SUPPORTED` (re-confirmation
  requires a new record with new provenance). `replace=True` validates the transition
  instead of rewriting identity history.

### Journal/operation integrity (`brain/journal_integrity.py`, new)

`verify_operation_journal(store, cycle_id=...)` returns a
`JournalIntegrityReport(consistent, operations_checked, events_checked, issues,
orphan_markers)`. It reports:

- `ORPHAN_MARKER` / `MISSING_MARKER` / `DUPLICATE_MARKER`
- `PREPARE_SEQ_MISMATCH`, `ROW_BEHIND_JOURNAL`
- `CONTRADICTORY_MARKERS` (row says COMMITTED while the journal says ABORTED, or the
  reverse)
- `UNKNOWN_STATE`, `MALFORMED_COMMIT_EVENT`, `DUPLICATE_PREPARE`,
  `TERMINAL_WITHOUT_PREPARE`, `PREPARED_WITHOUT_TERMINAL`

A retry after a legitimate abort (`prepared -> aborted -> prepared -> committed`) is
accepted; two open prepares for one task are not.

### Recovery protocol (`brain/recovery_protocol.py`, new)

Step vocabulary: `inspect_durable_state`, `verify_integrity`, `validate_checkpoint`,
`classify_operations`, `validate_evidence`, `validate_budget`, `reconstruct_owners`,
`verify_invariants`, `decide`.
Verdicts: `OK`, `FINALIZED`, `INCOMPLETE`, `REFUSED`, `SKIPPED`.
Classifications: `CLEAN`, `BOOKKEEPING_FINALIZED`, `MANUAL_REVIEW`,
`RECOVERY_REFUSED`, derived from the steps rather than set by hand.

### Runtime (`brain/cycle_runtime.py`)

- `_generation` tracks the durable generation this instance is based on.
  `_require_write_authority` refuses to mutate when a durable checkpoint exists that
  this instance never read; `expect_absent` closes the first-writer race.
- `_persist_snapshot(expected_generation=...)` makes one store call, so evidence and
  checkpoint cannot diverge.
- `record_evidence` / `update_evidence_status` are normal durable operations: their
  mutation and snapshot are one protocol step, and a failed write leaves the operation
  APPLIED and reports `RuntimeTransactionError` instead of accepting the record.
- `recover()` is the ordered protocol. It refuses restoration (`restored=False`) only
  when the durable state itself is untrustworthy: broken hash chain, missing checkpoint,
  invalid checkpoint, or unreadable evidence. A trustworthy checkpoint with an
  inconsistency is restored read-only (`restored=True`, `needs_reconciliation=True`,
  `MANUAL_REVIEW`) and nothing is finalized. APPLIED operations become finalization
  candidates and are committed only when the step loop ends with zero reasons.

### Reconciliation (`brain/runtime_reconciliation.py`)

`evidence_health` merges the checkpoint snapshot with the durable rows and returns
`(issues, findings, store)`. Divergence, a snapshot record with no durable row, and
referenced evidence that is expired, contradicted, unavailable or unsupported become
`EvidenceFinding`s attached to the recovery report. `EXPIRED` evidence blocks
finalization instead of being treated as support.

### Legacy replay (`brain/recovery_manager.py`)

`evidence_recorded` / `evidence_updated` are envelope markers, not state deltas. The
legacy replay path validates their shape and never replays them as facts.

## Verification

Commands were run in the worktree; results are the actual final counts.

| Command | Result |
| --- | --- |
| `python -m pytest tests -q` | **670 passed in 41.62 s** (baseline 633) |
| `python -m pytest tests/test_runtime_durability.py -q` | 27 passed |
| `python -m pytest tests/test_runtime_multiprocess.py -q` | 10 passed |
| `python -m pytest tests/test_cycle_runtime.py tests/test_runtime_faults.py tests/test_runtime_recovery_stress.py tests/test_runtime_reconciliation.py tests/test_runtime_wave_faults.py -q` | 73 passed |
| `python -m pytest tests/test_runtime_adversarial.py -q` | 24 passed |

`hypothesis` is not installed, so the model-based tests use a seeded generator and an
independent expected-state table, as in Mission 3.

The new tests, by claim:

- **Compare-and-swap**: two connections and two real processes that read the same
  generation cannot both write; the loser gets `CheckpointConflict`; the acknowledged
  revision is never silently lost; `expect_absent` closes the fresh-writer race; a
  runtime with a durable checkpoint must `recover()` before it may write.
- **Atomic bundle**: evidence and checkpoint land together; a forced checkpoint failure
  rolls the evidence back too, with no leftover marker and a valid chain.
- **Durable evidence**: survives reopen with checksummed provenance; a same-identity
  rewrite is journaled with both checksums; illegal transitions raise; a failed
  persistence call does not report success; expiry survives recovery and blocks
  finalization.
- **Journal integrity**: normal cycles are consistent; orphan, missing, duplicate and
  contradictory markers are detected; an APPLIED row with a commit marker and a
  COMMITTED row with an abort marker are both caught.
- **Recovery protocol**: a healthy recovery reports every step in order and classifies
  `CLEAN`; finalization is labelled `BOOKKEEPING_FINALIZED`; recovery touches no
  scheduler method and writes exactly one terminal marker; drift is `MANUAL_REVIEW`;
  the eight-point abrupt-death matrix asserts the recovered state, operation states,
  receipts and scheduler status, and asserts that the child's simulated external calls
  were not repeated.
- **Real interruption**: a child that dies inside an open `BEGIN IMMEDIATE` (and one
  killed with `Popen.kill()`) leaves no partial row, the chain verifies, and recovery is
  clean.
- **Strict decoding**: duplicate JSON keys in a durable evidence payload are rejected.

## Guarantees established (with evidence)

| Guarantee | Evidence label |
| --- | --- |
| A checkpoint write is compare-and-swap against one durable generation, across connections and processes. | Proven by `test_checkpoint_generation_is_compare_and_swap`, `test_two_connections_reading_the_same_base_cannot_both_write`, `test_two_processes_cannot_both_overwrite_the_same_checkpoint`. |
| Evidence and checkpoint are accepted or rejected together. | Proven by `test_evidence_and_checkpoint_are_written_in_one_transaction`, `test_a_failing_checkpoint_write_rolls_back_its_evidence` (forced SQLite trigger failure). |
| Accepted evidence is durable and its provenance is re-derivable from the journal. | Proven by `test_durable_evidence_survives_reopen_with_checksummed_provenance`, `test_a_status_transition_is_journaled_not_overwritten`. |
| Evidence status cannot be resurrected or silently downgraded. | Proven in memory and on the durable path by `test_durable_evidence_rejects_an_illegal_status_transition` plus the seeded model sequence. |
| A failed durable write is never reported as an accepted operation. | Proven by `test_a_failed_evidence_persistence_is_not_reported_as_success`. |
| Recovery compares the journal with operation rows and reports disagreement. | Proven by the journal-integrity tests and by recovery tests that assert `MANUAL_REVIEW` and non-empty reasons. |
| Recovery does not run external work and does not append duplicate operation markers. | Proven by `test_recovery_never_calls_the_workers_or_duplicates_operations` and the subprocess matrix's call log. |
| Abrupt process death at eight boundaries leaves a state that either recovers cleanly or is explicitly refused/incomplete. | Proven by `test_abrupt_process_death_preserves_a_recoverable_state` (8 parameters) and `test_os_level_kill_mid_transaction_leaves_no_partial_rows`. |
| Untrustworthy durable state is refused instead of guessed. | Proven by the existing corrupted-chain/corrupted-checkpoint tests, retained and now classified `RECOVERY_REFUSED`. |

## Guarantees not established / limitations

- **No distributed atomicity.** The supported multi-process configuration is N
  processes on one host sharing one SQLite file. Nothing here claims multi-host,
  network-filesystem or replicated safety. Two processes may still interleave at the
  level of separate operations; only the checkpoint row is compare-and-swap.
- **No power-loss proof.** `os._exit` and `kill` terminate the process; they do not cut
  power or flush caches. `synchronous=FULL` is configured and documented, but the test
  suite cannot prove that a lying disk controller preserves a commit.
- **Live owners remain authoritative between checkpoints.** A mutation that succeeded in
  memory but whose snapshot failed is exactly an APPLIED operation: recovery reports it,
  it is not replayed. Direct `EvidenceStore.add()` calls outside the runtime are not
  durable until the next checkpoint; `record_evidence()` is the durable path.
- **Recovery refuses, it does not repair.** There is no operator command to resolve a
  `MANUAL_REVIEW` cycle (O4 remains open). `recover()` restores a read-only view and
  preserves the findings.
- **The legacy `RecoveryManager` replay path is separate** from the hardened
  `CycleRuntime.recover()`. It handles evidence markers conservatively but is not the
  path under test here.
- **Budget accounting is still caller-reported** (O7). Recovery validates the snapshot
  shape and limits, not real token usage.
- **Not tested**: disk full, WAL growth/checkpoint starvation, clock skew, hostile
  tampering with SQLite files, long-running many-process soak.

## Interview traceability

Source: `docs/ACA2_PRE_REPOSITORY_PHASE_HISTORY.md` (reconstructed summary, not a
verbatim archive).

| Recorded requirement | Implementation | Evidence |
| --- | --- | --- |
| "checkpoints and cancellation/recovery are required" with hard limits (line 22) | Generation-guarded checkpoints, durable evidence, explicit recovery protocol, budget validation, refusal instead of retry | CAS, bundle, protocol and budget-step tests |
| Evidence provenance and uncertainty are explicit; states include supported, contradicted, inconclusive, unverified, expired (line 19) | `EvidenceStore` transition policy, durable checksummed rows, `EvidenceFinding` categories, expiry blocks finalization | evidence tests, seeded model |
| Autonomy with intervention only for genuinely unresolved situations (line 13) | Clean recovery finalizes bookkeeping without a human; anything unresolved is `MANUAL_REVIEW` with preserved reasons | classification tests |
| Iterative cognition revisits evidence as contradictions emerge (line 14) | `CONTRADICTED` cannot be silently upgraded; contradiction is reported, not erased | adversarial + transition tests |
| Second brain links carry provenance and conflict information (line 16) | Journaled old/new evidence checksums; no silent overwrite on duplicate identity | provenance/duplicate tests |
| Evidence-aware perception with validation (line 28) | Referenced evidence is revalidated against the durable store during recovery | `evidence_health` tests |

## Open issues and next mission

1. O4: a mutating operator command for `MANUAL_REVIEW` cycles (resolve/abandon with an
   audited record) is still missing.
2. O2: define and test the boundary of the supported multi-process model explicitly
   (for example, one writer process plus read-only inspectors), or add a lease.
3. Power-loss: if this matters, add a fault-injection disk layer or an external
   fsync-verification harness; do not claim it before then.
4. The legacy `RecoveryManager` should either be deleted or routed through the same
   integrity checks, so there is one recovery story.
5. O7: measure real execution cost instead of trusting caller-reported usage.

Recommended next mission: **operator-driven reconciliation and a single recovery
path**, with O4 as the deliverable and the legacy replay path folded into
`CycleRuntime.recover()`.
