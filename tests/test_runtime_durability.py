"""Durability, evidence provenance and recovery-protocol tests for ACA 2.0.

Everything here is local and deterministic. The tests do not claim distributed
atomicity: they cover one SQLite database reached by several connections and
several processes, which is the only configuration the runtime supports.
"""
import hashlib
import random
import sqlite3
import time

import pytest

from brain.cognitive_state_manager import CognitiveStateManager
from brain.contracts import CycleStatus, EvidenceRecord, EvidenceStatus
from brain.cycle_runtime import CycleRuntime, RuntimeTransactionError
from brain.journal_integrity import verify_operation_journal
from brain.local_event_store import (CheckpointConflict, IntegrityError,
                                     LocalEventStore, _canonical)
from brain import recovery_protocol
from brain.task_orchestrator import AgentScheduler

from runtime_harness import (build_runtime, criteria, evidence_record, reserve,
                             start, success_result, to_delegating)


def checkpoint(cycle_id="cycle-1"):
    return {"cycle_id": cycle_id, "status": "PLANNING", "goal": "durable test"}


def evidence_payload(evidence_id="ev-1", status="SUPPORTED", **extra):
    payload = {"evidence_id": evidence_id, "source": "local-note",
               "status": status, "excerpt": "local evidence", "captured_at": 10.0,
               "expires_at": None, "metadata": {}}
    payload.update(extra)
    return payload


# -- optimistic concurrency ------------------------------------------------

def test_checkpoint_generation_is_compare_and_swap(tmp_path):
    path = str(tmp_path / "cas.db")
    a = LocalEventStore(path)
    b = LocalEventStore(path)
    first = a.save_runtime_checkpoint("cycle-1", checkpoint=checkpoint(), revision=1)
    assert first["generation"] == 1

    with pytest.raises(CheckpointConflict):
        b.save_runtime_checkpoint("cycle-1", checkpoint=checkpoint(), revision=2,
                                  expected_generation=0)
    # The loser wrote nothing: generation, revision and checksum are unchanged.
    loaded = a.load_runtime_checkpoint("cycle-1")
    assert loaded["payload"]["revision"] == 1
    assert loaded["generation"] == 1
    assert b.checkpoint_generation("cycle-1") == 1
    a.close()
    b.close()


def test_two_connections_reading_the_same_base_cannot_both_write(tmp_path):
    path = str(tmp_path / "cas2.db")
    a = LocalEventStore(path)
    b = LocalEventStore(path)
    a.save_runtime_checkpoint("cycle-1", checkpoint=checkpoint(), revision=1)
    base = a.checkpoint_generation("cycle-1")
    assert b.checkpoint_generation("cycle-1") == base

    a.save_runtime_checkpoint("cycle-1", checkpoint=checkpoint(), revision=2,
                              expected_generation=base)
    with pytest.raises(CheckpointConflict):
        b.save_runtime_checkpoint("cycle-1", checkpoint=checkpoint(), revision=3,
                                  expected_generation=base)
    assert a.load_runtime_checkpoint("cycle-1")["payload"]["revision"] == 2
    a.close()
    b.close()


def test_expect_absent_closes_the_first_writer_race(tmp_path):
    store = LocalEventStore(str(tmp_path / "absent.db"))
    store.save_runtime_checkpoint("cycle-1", checkpoint=checkpoint(), revision=1)
    with pytest.raises(CheckpointConflict):
        store.save_runtime_checkpoint("cycle-1", checkpoint=checkpoint(), revision=2,
                                      expect_absent=True)
    assert store.checkpoint_generation("cycle-1") == 1
    store.close()


def test_a_runtime_must_recover_before_it_may_overwrite(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    ctx.store.close()

    fresh_state = CognitiveStateManager.create(ctx.cycle_id, "goal")
    reopened = LocalEventStore(str(tmp_path / "events.db"))
    bystander = CycleRuntime(fresh_state, AgentScheduler(max_parallel=1), reopened,
                             budget=ctx.budget, evidence=ctx.evidence)
    with pytest.raises(RuntimeTransactionError, match="recover"):
        bystander.transition(CycleStatus.UNDERSTANDING, op_id="op-blind")
    reporter = CycleRuntime(fresh_state, AgentScheduler(max_parallel=1), reopened,
                            budget=ctx.budget, evidence=ctx.evidence)
    assert reporter.recover().restored is True
    # After recovery the instance learns the durable generation and may write.
    assert reopened.checkpoint_generation(ctx.cycle_id) == 1
    reopened.close()


# -- atomic evidence + checkpoint bundle -----------------------------------

def test_evidence_and_checkpoint_are_written_in_one_transaction(tmp_path):
    store = LocalEventStore(str(tmp_path / "bundle.db"))
    saved = store.save_runtime_checkpoint(
        "cycle-1", checkpoint=checkpoint(), revision=1,
        evidence={"ev-1": evidence_payload()})
    assert saved["evidence_recorded"] == 1
    assert store.load_evidence("cycle-1")["ev-1"]["status"] == "SUPPORTED"
    store.close()


def test_a_failing_checkpoint_write_rolls_back_its_evidence(tmp_path):
    path = str(tmp_path / "rollback.db")
    store = LocalEventStore(path)
    store.save_runtime_checkpoint("cycle-1", checkpoint=checkpoint(), revision=1,
                                  evidence={"ev-1": evidence_payload()})
    store._db.execute(
        "CREATE TRIGGER refuse_update BEFORE UPDATE ON runtime_checkpoints "
        "BEGIN SELECT RAISE(ABORT, 'simulated checkpoint failure'); END")
    store._db.commit()

    with pytest.raises(sqlite3.IntegrityError):
        store.save_runtime_checkpoint(
            "cycle-1", checkpoint=checkpoint(), revision=2,
            evidence={"ev-2": evidence_payload("ev-2")})

    # Neither the new evidence nor a journal marker for it survived the rollback.
    assert "ev-2" not in store.load_evidence("cycle-1")
    types = [event["event_type"] for event in store.events(cycle_id="cycle-1")]
    assert types.count("evidence_recorded") == 1
    loaded = store.load_runtime_checkpoint("cycle-1")
    assert loaded["payload"]["revision"] == 1
    assert loaded["generation"] == 1
    assert store.verify() is True
    store.close()


# -- durable evidence -------------------------------------------------------

def test_durable_evidence_survives_reopen_with_checksummed_provenance(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    record = EvidenceRecord("ev-1", "local-note", EvidenceStatus.SUPPORTED,
                            excerpt="quoted fact", captured_at=5.0,
                            expires_at=99.0, metadata={"origin": "unit"})
    ctx.runtime.record_evidence(record, op_id="op-evidence")
    ctx.store.close()

    reopened = LocalEventStore(str(tmp_path / "events.db"))
    durable = reopened.load_evidence(ctx.cycle_id)
    assert durable["ev-1"]["expires_at"] == 99.0
    assert durable["ev-1"]["metadata"] == {"origin": "unit"}

    marker = [event for event in reopened.events(cycle_id=ctx.cycle_id)
              if event["event_type"] == "evidence_recorded"
              and event["payload"]["evidence_id"] == "ev-1"]
    assert len(marker) == 1
    expected = hashlib.sha256(
        _canonical(durable["ev-1"]).encode("utf-8")).hexdigest()
    assert marker[0]["payload"]["checksum"] == expected
    assert reopened.verify() is True

    state = CognitiveStateManager.create(ctx.cycle_id, "goal")
    runtime = CycleRuntime(state, AgentScheduler(max_parallel=1), reopened)
    report = runtime.recover()
    assert report.restored is True
    restored = report.restored_evidence.get("ev-1")
    assert restored is not None
    assert restored.status is EvidenceStatus.SUPPORTED
    assert restored.expires_at == 99.0
    reopened.close()


def test_duplicate_evidence_identity_is_journaled_not_silently_overwritten(tmp_path):
    store = LocalEventStore(str(tmp_path / "dupes.db"))
    store.save_evidence("cycle-1", {"ev-1": evidence_payload(excerpt="first")})
    # A same-identity rewrite is an explicit, auditable change here (the
    # in-memory EvidenceStore still refuses a plain duplicate add). Both
    # checksums are journaled, so it can never be a silent overwrite.
    store.save_evidence("cycle-1", {"ev-1": evidence_payload(excerpt="second")})
    events = [event for event in store.events(cycle_id="cycle-1")
              if event["event_type"] in {"evidence_recorded", "evidence_updated"}]
    assert len(events) == 2
    assert events[1]["payload"]["previous_checksum"] == events[0]["payload"]["checksum"]
    assert events[1]["payload"]["checksum"] != events[0]["payload"]["checksum"]
    assert store.load_evidence("cycle-1")["ev-1"]["excerpt"] == "second"
    # Equal content is idempotent, so a retried bundle is harmless.
    assert store.save_evidence("cycle-1", {
        "ev-1": evidence_payload(excerpt="second")})["recorded"] == 0
    store.close()


def test_durable_evidence_rejects_an_illegal_status_transition(tmp_path):
    store = LocalEventStore(str(tmp_path / "status.db"))
    store.save_evidence("cycle-1", {"ev-1": evidence_payload(status="EXPIRED")})
    with pytest.raises(IntegrityError):
        store.save_evidence("cycle-1", {"ev-1": evidence_payload(status="SUPPORTED")})
    assert store.load_evidence("cycle-1")["ev-1"]["status"] == "EXPIRED"
    store.close()


def test_a_status_transition_is_journaled_not_overwritten(tmp_path):
    store = LocalEventStore(str(tmp_path / "transition.db"))
    store.save_evidence("cycle-1", {"ev-1": evidence_payload(status="UNVERIFIED")})
    store.save_evidence("cycle-1", {"ev-1": evidence_payload(status="SUPPORTED")})
    events = [event for event in store.events(cycle_id="cycle-1")
              if event["event_type"] in {"evidence_recorded", "evidence_updated"}]
    assert [event["event_type"] for event in events] == [
        "evidence_recorded", "evidence_updated"]
    update = events[1]["payload"]
    assert update["previous_checksum"] == events[0]["payload"]["checksum"]
    assert (update["status_from"], update["status_to"]) == ("UNVERIFIED", "SUPPORTED")
    assert store.load_evidence("cycle-1")["ev-1"]["status"] == "SUPPORTED"
    store.close()


def test_expired_evidence_is_durable_and_blocks_recovery_finalization(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    dispatched = reserve(ctx.runtime)
    start(ctx.runtime, dispatched.payload["assignment_id"])
    evidence_record(ctx.evidence, expires_at=99.0)
    ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    ctx.runtime.update_evidence_status("ev-1", EvidenceStatus.EXPIRED,
                                       op_id="op-expire")

    report = ctx.runtime.recover()
    assert report.restored is True
    restored = report.restored_evidence.get("ev-1")
    assert restored.status is EvidenceStatus.EXPIRED
    assert restored.expires_at == 99.0
    assert report.needs_reconciliation is True
    assert report.classification == recovery_protocol.MANUAL_REVIEW
    assert any("expired evidence is still referenced" in reason
               for reason in report.reasons)
    assert ("ev-1", "expired") in {(finding.evidence_id, finding.category)
                                    for finding in report.evidence_findings}
    ctx.store.close()


def test_a_failed_evidence_persistence_is_not_reported_as_success(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    before = len(ctx.store.events(cycle_id=ctx.cycle_id))

    def fail(*_args, **_kwargs):
        raise sqlite3.OperationalError("simulated durable-store failure")

    ctx.store.save_runtime_checkpoint = fail
    with pytest.raises(RuntimeTransactionError, match="durable persistence failed"):
        ctx.runtime.record_evidence(
            EvidenceRecord("ev-1", "local-note", EvidenceStatus.SUPPORTED),
            op_id="op-evidence")
    # The live owner changed, but nothing was durably accepted.
    assert "ev-1" not in ctx.store.load_evidence(ctx.cycle_id)
    assert ctx.evidence.get("ev-1") is not None
    assert ctx.store.get_operation("op-evidence")["state"] == "APPLIED"
    assert len(ctx.store.events(cycle_id=ctx.cycle_id)) == before + 2
    ctx.store.close()


# -- journal / operation cross-verification --------------------------------

def test_journal_integrity_is_consistent_for_a_normal_cycle(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    report = verify_operation_journal(ctx.store, cycle_id=ctx.cycle_id)
    assert report.consistent is True
    assert report.issues == ()
    ctx.store.close()


def test_an_orphan_operation_marker_is_detected(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    ctx.store.append(ctx.cycle_id, "operation_prepared",
                     {"op_id": "op-ghost", "kind": "noop"})
    report = verify_operation_journal(ctx.store, cycle_id=ctx.cycle_id)
    assert report.consistent is False
    assert "ORPHAN_MARKER" in report.codes
    recovery = ctx.runtime.recover()
    assert recovery.restored is True
    assert recovery.needs_reconciliation is True
    ctx.store.close()


def test_a_committed_row_without_journal_markers_is_not_trusted(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    now = time.time()
    ctx.store._db.execute(
        "INSERT INTO operations(op_id,cycle_id,kind,request_hash,state,request,result,"
        "prepare_seq,applied_seq,commit_seq,created_at,updated_at) "
        "VALUES('op-fake','cycle-1','noop','h','COMMITTED','{}','{\"revision\":0}',"
        "1,2,3,?,?)", (now, now))
    ctx.store._db.commit()
    report = verify_operation_journal(ctx.store, cycle_id=ctx.cycle_id)
    assert report.consistent is False
    assert "MISSING_MARKER" in report.codes
    recovery = ctx.runtime.recover()
    assert recovery.restored is True
    assert recovery.needs_reconciliation is True
    assert recovery.classification == recovery_protocol.MANUAL_REVIEW
    ctx.store.close()


def test_duplicate_operation_markers_are_detected(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    ctx.store.prepare_operation(ctx.cycle_id, "op-x", "noop", {"a": 1})
    ctx.store.append(ctx.cycle_id, "operation_prepared",
                     {"op_id": "op-x", "kind": "noop"})
    report = verify_operation_journal(ctx.store, cycle_id=ctx.cycle_id)
    assert "DUPLICATE_MARKER" in report.codes
    ctx.store.close()


def test_a_result_commit_retry_after_abort_is_legal(tmp_path):
    store = LocalEventStore(str(tmp_path / "envelopes.db"))
    payload = {"task_id": "task-1", "agent_id": "agent-a"}
    store.append("cycle-1", "result_commit_prepared", payload)
    store.append("cycle-1", "result_commit_aborted",
                 dict(payload, compensation_succeeded=True))
    store.append("cycle-1", "result_commit_prepared", payload)
    store.append("cycle-1", "result_commit_committed",
                 dict(payload, scheduler_status="SUCCEEDED"))
    report = verify_operation_journal(store, cycle_id="cycle-1")
    assert report.consistent is True, report.issues
    store.close()


def test_two_open_prepares_for_one_task_are_rejected(tmp_path):
    store = LocalEventStore(str(tmp_path / "envelopes2.db"))
    payload = {"task_id": "task-1", "agent_id": "agent-a"}
    store.append("cycle-1", "result_commit_prepared", payload)
    store.append("cycle-1", "result_commit_prepared", payload)
    report = verify_operation_journal(store, cycle_id="cycle-1")
    assert "DUPLICATE_PREPARE" in report.codes
    store.close()


def test_applied_row_with_a_commit_marker_is_inconsistent(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    ctx.store._db.execute(
        "UPDATE operations SET state='APPLIED' WHERE op_id='initialize'")
    ctx.store._db.commit()
    report = verify_operation_journal(ctx.store, cycle_id=ctx.cycle_id)
    assert "ROW_BEHIND_JOURNAL" in report.codes
    ctx.store.close()


def test_contradictory_terminal_markers_are_detected(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    ctx.store._db.execute(
        "UPDATE operations SET state='ABORTED' WHERE op_id='initialize'")
    ctx.store._db.commit()
    report = verify_operation_journal(ctx.store, cycle_id=ctx.cycle_id)
    assert "CONTRADICTORY_MARKERS" in report.codes
    ctx.store.close()


def test_duplicate_json_keys_in_durable_evidence_are_rejected(tmp_path):
    store = LocalEventStore(str(tmp_path / "dupkeys.db"))
    store.save_evidence("cycle-1", {"ev-1": evidence_payload()})
    encoded = store._db.execute(
        "SELECT payload FROM evidence_records WHERE cycle_id='cycle-1' "
        "AND evidence_id='ev-1'").fetchone()[0]
    tampered = encoded[:-1] + ',"source":"silently-replaced"}'
    store._db.execute(
        "UPDATE evidence_records SET payload=? WHERE cycle_id='cycle-1' "
        "AND evidence_id='ev-1'", (tampered,))
    store._db.commit()
    with pytest.raises(IntegrityError, match="duplicate JSON key"):
        store.load_evidence("cycle-1")
    store.close()


# -- explicit recovery protocol -------------------------------------------

def completed_cycle(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    evidence_record(ctx.evidence)
    dispatched = reserve(ctx.runtime)
    start(ctx.runtime, dispatched.payload["assignment_id"])
    ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    ctx.runtime.verify(op_id="op-verify")
    ctx.runtime.reflect(criteria(), op_id="op-reflect")
    ctx.runtime.complete(op_id="op-complete")
    return ctx


def test_healthy_recovery_reports_every_protocol_step_in_order(tmp_path):
    ctx = completed_cycle(tmp_path)
    report = ctx.runtime.recover()
    assert report.restored is True
    assert [step.name for step in report.protocol] == list(recovery_protocol.STEPS)
    assert all(step.verdict == recovery_protocol.OK for step in report.protocol)
    assert report.classification == recovery_protocol.CLEAN
    assert report.needs_reconciliation is False
    assert report.reasons == ()
    ctx.store.close()


def test_recovery_finalization_is_labelled_as_bookkeeping(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    original = ctx.store.commit_operation

    def crash(*_args, **_kwargs):
        raise RuntimeError("simulated commit-marker failure")

    ctx.store.commit_operation = crash
    with pytest.raises(RuntimeTransactionError):
        ctx.runtime.transition(CycleStatus.UNDERSTANDING, op_id="op-u")
    ctx.store.commit_operation = original

    report = ctx.runtime.recover()
    assert "op-u" in report.committed_operations
    assert report.classification == recovery_protocol.BOOKKEEPING_FINALIZED
    assert report.needs_reconciliation is False
    assert any(step.verdict == recovery_protocol.FINALIZED
               for step in report.protocol)
    ctx.store.close()


def test_recovery_never_calls_the_workers_or_duplicates_operations(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    evidence_record(ctx.evidence)
    dispatched = reserve(ctx.runtime)
    start(ctx.runtime, dispatched.payload["assignment_id"])
    ctx.runtime.ingest_result(success_result(), op_id="op-ingest")
    ctx.runtime.verify(op_id="op-verify")
    original = ctx.store.commit_operation
    ctx.store.commit_operation = lambda *_a, **_k: (_ for _ in ()).throw(
        RuntimeError("simulated"))
    with pytest.raises(RuntimeTransactionError):
        ctx.runtime.reflect(criteria(), op_id="op-reflect")
    ctx.store.commit_operation = original

    operations_before = ctx.store.operations(cycle_id=ctx.cycle_id)
    events_before = len(ctx.store.events(cycle_id=ctx.cycle_id))
    live_scheduler = ctx.scheduler.snapshot()
    live_state = ctx.state.snapshot().checkpoint.to_dict()

    def forbidden(*_args, **_kwargs):
        raise AssertionError("recovery executed external work")

    ctx.scheduler.start = forbidden
    ctx.scheduler.finish = forbidden
    ctx.scheduler.add_tasks = forbidden
    report = ctx.runtime.recover()

    assert report.restored is True
    assert "op-reflect" in report.committed_operations
    # Only the terminal bookkeeping marker was appended.
    operations_after = ctx.store.operations(cycle_id=ctx.cycle_id)
    assert [(op["op_id"], op["state"]) for op in operations_after] == [
        (op["op_id"], "COMMITTED" if op["op_id"] == "op-reflect" else op["state"])
        for op in operations_before]
    assert len(ctx.store.events(cycle_id=ctx.cycle_id)) == events_before + 1
    # Live owners are untouched: recovery built independent ones.
    assert ctx.scheduler.snapshot() == live_scheduler
    assert ctx.state.snapshot().checkpoint.to_dict() == live_state
    assert report.restored_scheduler is not ctx.scheduler
    assert report.restored_state is not ctx.state
    ctx.store.close()


def test_recovery_refuses_to_claim_a_healthy_state_after_evidence_drift(tmp_path):
    ctx = build_runtime(tmp_path)
    ctx.runtime.initialize()
    to_delegating(ctx.runtime)
    evidence_record(ctx.evidence)
    ctx.runtime.checkpoint(op_id="op-checkpoint")
    # The checkpoint snapshot records ev-1; the durable row is then removed.
    ctx.store._db.execute(
        "DELETE FROM evidence_records WHERE cycle_id=? AND evidence_id='ev-1'",
        (ctx.cycle_id,))
    ctx.store._db.commit()

    report = ctx.runtime.recover()
    assert report.restored is True
    assert report.needs_reconciliation is True
    assert report.classification == recovery_protocol.MANUAL_REVIEW
    assert any("no durable evidence record" in reason for reason in report.reasons)
    ctx.store.close()


# -- deterministic model-based sequences ----------------------------------

# An independent copy of the documented status policy. If the implementation
# drifts from this table, the seeded sequence below fails instead of silently
# accepting a new transition.
_MODEL_TRANSITIONS = {
    "UNVERIFIED": {"UNVERIFIED", "SUPPORTED", "CONTRADICTED", "INCONCLUSIVE", "EXPIRED"},
    "SUPPORTED": {"SUPPORTED", "UNVERIFIED", "CONTRADICTED", "INCONCLUSIVE", "EXPIRED"},
    "INCONCLUSIVE": {"INCONCLUSIVE", "UNVERIFIED", "SUPPORTED", "CONTRADICTED", "EXPIRED"},
    "CONTRADICTED": {"CONTRADICTED", "UNVERIFIED", "EXPIRED"},
    "EXPIRED": {"EXPIRED"},
}
_STATUSES = sorted(_MODEL_TRANSITIONS)


def test_seeded_evidence_sequences_match_an_independent_model(tmp_path):
    rng = random.Random(20261202)
    store = LocalEventStore(str(tmp_path / "model.db"))
    model = {}
    for step in range(250):
        evidence_id = f"ev-{rng.randrange(7)}"
        if evidence_id not in model:
            payload = evidence_payload(evidence_id, status="UNVERIFIED",
                                       metadata={"step": step})
            store.save_evidence("cycle-1", {evidence_id: payload})
            model[evidence_id] = payload
        else:
            current = model[evidence_id]["status"]
            target = rng.choice(_STATUSES)
            payload = dict(model[evidence_id], status=target,
                           excerpt=f"rewrite-{step}")
            if target in _MODEL_TRANSITIONS[current]:
                store.save_evidence("cycle-1", {evidence_id: payload})
                model[evidence_id] = payload
            else:
                with pytest.raises(IntegrityError):
                    store.save_evidence("cycle-1", {evidence_id: payload})
                assert store.load_evidence("cycle-1") == model
        assert store.load_evidence("cycle-1") == model
        assert store.verify() is True
    store.close()


def test_seeded_checkpoint_cas_never_loses_an_acknowledged_write(tmp_path):
    path = str(tmp_path / "cas-model.db")
    writers = [LocalEventStore(path), LocalEventStore(path)]
    rng = random.Random(20261202)
    persisted = None
    for step in range(120):
        writer = writers[rng.randrange(2)]
        expected = writer.checkpoint_generation("cycle-1")
        revision = rng.randrange(10_000)
        try:
            writer.save_runtime_checkpoint(
                "cycle-1", checkpoint=checkpoint(), revision=revision,
                expected_generation=expected)
        except CheckpointConflict:
            # A rejected write must not change the acknowledged revision.
            pass
        else:
            persisted = revision
        assert writers[0].load_runtime_checkpoint("cycle-1")["payload"]["revision"] \
            == persisted
        assert writers[0].verify() is True
    for writer in writers:
        writer.close()

