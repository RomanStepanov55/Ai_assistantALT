"""SQLite event journal and checkpoint persistence foundation (local-only)."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from typing import Any, Dict, Optional


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class IntegrityError(ValueError):
    pass


def _no_duplicate_keys(pairs):
    """Reject duplicate keys instead of silently keeping the last one.

    ``json.loads`` collapses duplicates, which could make a corrupted or
    tampered evidence/checkpoint payload look smaller and healthier than it is.
    """
    result = {}
    for key, value in pairs:
        if key in result:
            raise IntegrityError(f"duplicate JSON key in stored payload: {key}")
        result[key] = value
    return result


def _loads_strict(encoded: str):
    return json.JSONDecoder(object_pairs_hook=_no_duplicate_keys).decode(encoded)


class OperationConflict(RuntimeError):
    """The same operation ID was reused with a different request."""


class OperationStateError(RuntimeError):
    """An operation transition is not valid in its current durable state."""


class CheckpointConflict(RuntimeError):
    """A durable checkpoint changed since the caller last observed it.

    Raised by the compare-and-swap in :meth:`LocalEventStore.save_runtime_checkpoint`.
    It is the guard that stops two runtime instances (in one process or in
    separate processes) from silently overwriting each other's cycle state.
    """


class LocalEventStore:
    """Append-only event log with hash chaining and checkpoint storage.

    The caller supplies the SQLite path. No network, implicit path, or runtime wiring.
    """

    GENESIS = "0" * 64

    def __init__(self, path: str):
        if not isinstance(path, str) or not path.strip():
            raise ValueError("SQLite path must be explicit and non-empty")
        self._db = sqlite3.connect(path)
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA journal_mode=WAL")
        # WAL with synchronous=NORMAL acknowledges a commit before the WAL is
        # fsynced, so an OS/power failure can silently drop acknowledged
        # writes. FULL costs one fsync per commit and keeps the "durable" in
        # durable state honest. It still does not survive hardware that lies
        # about flushes; no test in this repo proves power-loss safety.
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                cycle_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                payload TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                event_hash TEXT NOT NULL UNIQUE
            )
        """)
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS checkpoints (
                cycle_id TEXT PRIMARY KEY,
                seq INTEGER NOT NULL,
                payload TEXT NOT NULL,
                event_hash TEXT NOT NULL
            )
        """)
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS operations (
                op_id TEXT PRIMARY KEY,
                cycle_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                request_hash TEXT NOT NULL,
                state TEXT NOT NULL,
                request TEXT NOT NULL,
                result TEXT,
                prepare_seq INTEGER NOT NULL,
                applied_seq INTEGER,
                commit_seq INTEGER,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        self._db.execute("""
            CREATE INDEX IF NOT EXISTS operations_cycle_idx
            ON operations(cycle_id, prepare_seq)
        """)
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS runtime_checkpoints (
                cycle_id TEXT PRIMARY KEY,
                journal_seq INTEGER NOT NULL,
                payload TEXT NOT NULL,
                checksum TEXT NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        # Durable evidence, keyed per cycle. Evidence is not a blob inside the
        # checkpoint: it gets its own rows so an accepted record survives even
        # when a later checkpoint write is the one that fails, and so recovery
        # can compare the checkpoint's evidence view against the real store.
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS evidence_records (
                cycle_id TEXT NOT NULL,
                evidence_id TEXT NOT NULL,
                payload TEXT NOT NULL,
                checksum TEXT NOT NULL,
                recorded_seq INTEGER NOT NULL,
                updated_at REAL NOT NULL,
                PRIMARY KEY (cycle_id, evidence_id)
            )
        """)
        # ``generation`` is the optimistic-concurrency token for a cycle's
        # checkpoint row. Older databases predate it, so add it in place.
        columns = {row[1] for row in
                   self._db.execute("PRAGMA table_info(runtime_checkpoints)").fetchall()}
        if "generation" not in columns:
            self._db.execute(
                "ALTER TABLE runtime_checkpoints ADD COLUMN generation INTEGER NOT NULL DEFAULT 0")
        self._db.commit()

    @staticmethod
    def _hash(seq: int, cycle_id: str, event_type: str, payload: str, prev_hash: str) -> str:
        data = _canonical({"seq": seq, "cycle_id": cycle_id, "event_type": event_type,
                           "payload": payload, "prev_hash": prev_hash})
        return hashlib.sha256(data.encode("utf-8")).hexdigest()

    def _begin_write(self) -> None:
        """Serialize writers so the hash chain cannot fork under concurrency.

        Without an immediate write lock two connections can read the same tail
        and both append ``tail+1``; the second insert then gets a different
        autoincrement rowid than the sequence used to compute its hash, and the
        journal only discovers the damage later at ``verify()``. Taking the
        write lock before reading the tail makes the read+insert one critical
        section (single SQLite database; still not a distributed transaction).
        """
        if not self._db.in_transaction:
            self._db.execute("BEGIN IMMEDIATE")

    def _append_tx(self, cycle_id: str, event_type: str, payload: dict) -> dict:
        """Append inside the caller's transaction (no implicit commit)."""
        encoded = _canonical(payload)
        self._begin_write()
        row = self._db.execute("SELECT seq,event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        prev_hash = row[1] if row else self.GENESIS
        seq = (row[0] + 1) if row else 1
        event_hash = self._hash(seq, cycle_id, event_type, encoded, prev_hash)
        cursor = self._db.execute(
            "INSERT INTO events(cycle_id,event_type,payload,prev_hash,event_hash) VALUES(?,?,?,?,?)",
            (cycle_id, event_type, encoded, prev_hash, event_hash))
        if cursor.lastrowid != seq:
            raise IntegrityError("journal sequence diverged from its hash position")
        return {"seq": seq, "cycle_id": cycle_id, "event_type": event_type,
                "payload": _loads_strict(encoded), "prev_hash": prev_hash, "event_hash": event_hash}

    def append(self, cycle_id: str, event_type: str, payload: dict) -> dict:
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ValueError("cycle_id must be non-empty")
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("event_type must be non-empty")
        if not isinstance(payload, dict):
            raise TypeError("payload must be a dict")
        with self._db:
            return self._append_tx(cycle_id, event_type, payload)

    def events(self, *, cycle_id: Optional[str] = None, after_seq: int = 0) -> list:
        if isinstance(after_seq, bool) or not isinstance(after_seq, int) or after_seq < 0:
            raise ValueError("after_seq must be a non-negative integer")
        if cycle_id is not None and (not isinstance(cycle_id, str) or not cycle_id.strip()):
            raise ValueError("cycle_id must be non-empty or None")
        if cycle_id is None:
            rows = self._db.execute("SELECT seq,cycle_id,event_type,payload,prev_hash,event_hash FROM events WHERE seq>? ORDER BY seq", (after_seq,)).fetchall()
        else:
            rows = self._db.execute("SELECT seq,cycle_id,event_type,payload,prev_hash,event_hash FROM events WHERE cycle_id=? AND seq>? ORDER BY seq", (cycle_id, after_seq)).fetchall()
        return [{"seq": r[0], "cycle_id": r[1], "event_type": r[2], "payload": _loads_strict(r[3]),
                 "prev_hash": r[4], "event_hash": r[5]} for r in rows]

    def verify(self) -> bool:
        rows = self._db.execute("SELECT seq,cycle_id,event_type,payload,prev_hash,event_hash FROM events ORDER BY seq").fetchall()
        previous = self.GENESIS
        expected_seq = 1
        for seq, cycle_id, event_type, payload, prev_hash, event_hash in rows:
            if seq != expected_seq or prev_hash != previous:
                raise IntegrityError("event sequence or chain linkage is invalid")
            calculated = self._hash(seq, cycle_id, event_type, payload, prev_hash)
            if calculated != event_hash:
                raise IntegrityError("event hash mismatch")
            previous = event_hash
            expected_seq += 1
        return True

    def save_checkpoint(self, cycle_id: str, payload: dict) -> dict:
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ValueError("cycle_id must be non-empty")
        if not isinstance(payload, dict):
            raise TypeError("checkpoint payload must be a dict")
        encoded = _canonical(payload)
        with self._db:
            self._begin_write()
            self.verify()
            row = self._db.execute("SELECT seq,event_hash FROM events WHERE cycle_id=? ORDER BY seq DESC LIMIT 1", (cycle_id,)).fetchone()
            seq, event_hash = row if row else (0, self.GENESIS)
            self._db.execute("INSERT INTO checkpoints(cycle_id,seq,payload,event_hash) VALUES(?,?,?,?) ON CONFLICT(cycle_id) DO UPDATE SET seq=excluded.seq,payload=excluded.payload,event_hash=excluded.event_hash",
                             (cycle_id, seq, encoded, event_hash))
        return {"cycle_id": cycle_id, "seq": seq, "payload": _loads_strict(encoded), "event_hash": event_hash}

    def load_checkpoint(self, cycle_id: str) -> Optional[dict]:
        self.verify()
        row = self._db.execute("SELECT seq,payload,event_hash FROM checkpoints WHERE cycle_id=?", (cycle_id,)).fetchone()
        if row is None:
            return None
        seq, encoded, event_hash = row
        if seq == 0:
            if event_hash != self.GENESIS:
                raise IntegrityError("invalid empty checkpoint anchor")
        else:
            event = self._db.execute("SELECT event_hash FROM events WHERE seq=?", (seq,)).fetchone()
            if event is None or event[0] != event_hash:
                raise IntegrityError("checkpoint anchor mismatch")
        return {"cycle_id": cycle_id, "seq": seq, "payload": _loads_strict(encoded), "event_hash": event_hash}

    def close(self) -> None:
        self._db.close()

    # ------------------------------------------------------------------
    # Operation protocol: prepare / apply / commit / abort
    # ------------------------------------------------------------------
    # Each harness-visible mutation is preceded by a durable PREPARED record,
    # followed by APPLIED once every owner has accepted the change, and only
    # then COMMITTED. ABORTED is a terminal record for a prepared operation that
    # did not take effect. Recovery therefore never has to infer intent from an
    # event: the operation table is the single source of truth for that boundary.

    OPERATION_STATES = frozenset({"PREPARED", "APPLIED", "COMMITTED", "ABORTED"})

    @staticmethod
    def request_hash(kind: str, request: dict) -> str:
        return hashlib.sha256(_canonical({"kind": kind, "request": request}).encode("utf-8")).hexdigest()

    @staticmethod
    def _operation_row(row) -> dict:
        return {
            "op_id": row[0], "cycle_id": row[1], "kind": row[2],
            "request_hash": row[3], "state": row[4],
            "request": _loads_strict(row[5]),
            "result": _loads_strict(row[6]) if row[6] is not None else None,
            "prepare_seq": row[7], "applied_seq": row[8], "commit_seq": row[9],
            "created_at": row[10], "updated_at": row[11],
        }

    _OPERATION_COLUMNS = ("op_id,cycle_id,kind,request_hash,state,request,result,"
                          "prepare_seq,applied_seq,commit_seq,created_at,updated_at")

    def get_operation(self, op_id: str) -> Optional[dict]:
        if not isinstance(op_id, str) or not op_id.strip():
            raise ValueError("op_id must be non-empty")
        row = self._db.execute(
            f"SELECT {self._OPERATION_COLUMNS} FROM operations WHERE op_id=?", (op_id,)
        ).fetchone()
        return self._operation_row(row) if row else None

    def operations(self, *, cycle_id: str) -> list:
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ValueError("cycle_id must be non-empty")
        rows = self._db.execute(
            f"SELECT {self._OPERATION_COLUMNS} FROM operations WHERE cycle_id=? ORDER BY prepare_seq, op_id",
            (cycle_id,),
        ).fetchall()
        return [self._operation_row(row) for row in rows]

    def prepare_operation(self, cycle_id: str, op_id: str, kind: str, request: dict) -> dict:
        """Record durable intent; idempotent for an identical retried request."""
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ValueError("cycle_id must be non-empty")
        if not isinstance(op_id, str) or not op_id.strip():
            raise ValueError("op_id must be non-empty")
        if not isinstance(kind, str) or not kind.strip():
            raise ValueError("kind must be non-empty")
        if not isinstance(request, dict):
            raise TypeError("request must be a dict")
        digest = self.request_hash(kind, request)
        with self._db:
            row = self._db.execute(
                f"SELECT {self._OPERATION_COLUMNS} FROM operations WHERE op_id=?", (op_id,)
            ).fetchone()
            if row is not None:
                existing = self._operation_row(row)
                if (existing["cycle_id"], existing["kind"], existing["request_hash"]) != (
                        cycle_id, kind, digest):
                    raise OperationConflict(
                        f"operation {op_id} was prepared with a different request")
                if existing["state"] == "ABORTED":
                    raise OperationStateError(
                        f"operation {op_id} was aborted; use a new operation ID")
                existing["reused"] = True
                return existing
            event = self._append_tx(cycle_id, "operation_prepared",
                                    {"op_id": op_id, "kind": kind, "request_hash": digest})
            now = time.time()
            self._db.execute(
                "INSERT INTO operations(op_id,cycle_id,kind,request_hash,state,request,"
                "prepare_seq,created_at,updated_at) VALUES(?,?,?,?,'PREPARED',?,?,?,?)",
                (op_id, cycle_id, kind, digest, _canonical(request), event["seq"], now, now),
            )
            record = self.get_operation(op_id)
        record["reused"] = False
        return record

    def _require_operation(self, op_id: str) -> dict:
        record = self.get_operation(op_id)
        if record is None:
            raise OperationStateError(f"unknown operation: {op_id}")
        return record

    def apply_operation(self, op_id: str, result: dict) -> dict:
        """Mark all owners as having accepted the effect; idempotent."""
        if not isinstance(result, dict):
            raise TypeError("result must be a dict")
        with self._db:
            record = self._require_operation(op_id)
            if record["state"] == "APPLIED":
                if record["result"] != result:
                    raise OperationConflict(
                        f"operation {op_id} was applied with a different result")
                return record
            if record["state"] == "COMMITTED":
                if record["result"] != result:
                    raise OperationConflict(
                        f"operation {op_id} was already committed with a different result")
                return record
            if record["state"] == "ABORTED":
                raise OperationStateError(f"operation {op_id} was aborted")
            event = self._append_tx(record["cycle_id"], "operation_applied",
                                    {"op_id": op_id, "kind": record["kind"]})
            self._db.execute(
                "UPDATE operations SET state='APPLIED', result=?, applied_seq=?, updated_at=? "
                "WHERE op_id=?",
                (_canonical(result), event["seq"], time.time(), op_id),
            )
            return self.get_operation(op_id)

    def commit_operation(self, op_id: str, result: Optional[dict] = None) -> dict:
        """Terminal success marker; requires APPLIED. Idempotent for a retry."""
        with self._db:
            record = self._require_operation(op_id)
            if record["state"] == "COMMITTED":
                if result is not None and record["result"] != result:
                    raise OperationConflict(
                        f"operation {op_id} was committed with a different result")
                return record
            if record["state"] == "ABORTED":
                raise OperationStateError(f"operation {op_id} was aborted")
            if record["state"] == "PREPARED":
                # Committing without an apply would record an effect that no
                # owner accepted. It must be applied (or aborted) first.
                raise OperationStateError(
                    f"operation {op_id} cannot be committed before it is applied")
            if result is not None:
                if record["state"] == "APPLIED" and record["result"] != result:
                    raise OperationConflict(
                        f"operation {op_id} was applied with a different result")
                record["result"] = result
            event = self._append_tx(record["cycle_id"], "operation_committed",
                                    {"op_id": op_id, "kind": record["kind"]})
            self._db.execute(
                "UPDATE operations SET state='COMMITTED', result=COALESCE(?,result), "
                "applied_seq=COALESCE(applied_seq,?), commit_seq=?, updated_at=? WHERE op_id=?",
                (None if result is None else _canonical(result), event["seq"],
                 event["seq"], time.time(), op_id),
            )
            return self.get_operation(op_id)

    def abort_operation(self, op_id: str, reason: str) -> dict:
        """Terminal failure marker for a PREPARED attempt. Never for APPLIED."""
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("reason must be non-empty")
        with self._db:
            record = self._require_operation(op_id)
            if record["state"] == "ABORTED":
                return record
            if record["state"] == "COMMITTED":
                raise OperationStateError(f"operation {op_id} is already committed")
            if record["state"] == "APPLIED":
                # Owners may already hold the effect. Marking it ABORTED would
                # erase the only signal that reconciliation is required.
                raise OperationStateError(
                    f"operation {op_id} was applied and cannot be aborted; reconcile it")
            event = self._append_tx(record["cycle_id"], "operation_aborted",
                                    {"op_id": op_id, "kind": record["kind"],
                                     "reason": reason.strip()})
            self._db.execute(
                "UPDATE operations SET state='ABORTED', commit_seq=?, updated_at=? WHERE op_id=?",
                (event["seq"], time.time(), op_id),
            )
            return self.get_operation(op_id)

    # ------------------------------------------------------------------
    # Runtime checkpoints bind a full state snapshot to a journal position.
    # ------------------------------------------------------------------

    @staticmethod
    def _checkpoint_checksum(payload: dict, journal_seq: int) -> str:
        return hashlib.sha256(
            _canonical({"journal_seq": journal_seq, "payload": payload}).encode("utf-8")
        ).hexdigest()

    # ------------------------------------------------------------------
    # Durable evidence. A record is identified by (cycle, evidence_id). The
    # first write is journaled as ``evidence_recorded``; a later legitimate
    # mutation (status transition, explicit replacement) is journaled as
    # ``evidence_updated`` with the old and new checksums, so provenance can be
    # re-derived from the append-only chain. A mutation is never silent: an
    # unsupported status transition raises instead of rewriting history.
    # ------------------------------------------------------------------

    @staticmethod
    def _evidence_checksum(payload: dict) -> str:
        return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()

    @staticmethod
    def _validate_evidence_transition(evidence_id: str, old: str, new: str) -> None:
        from .contracts import EvidenceStatus
        from .evidence_store import allowed_status_transition

        try:
            old_status, new_status = EvidenceStatus(old), EvidenceStatus(new)
        except ValueError as exc:
            raise IntegrityError(
                f"evidence {evidence_id} has an unknown status: {old!r} -> {new!r}") from exc
        if not allowed_status_transition(old_status, new_status):
            raise IntegrityError(
                f"evidence {evidence_id} cannot move from {old} to {new}")

    def _append_evidence_tx(self, cycle_id: str, records: dict) -> int:
        """Record or update evidence rows inside the caller's transaction."""
        if not isinstance(records, dict):
            raise TypeError("evidence records must be a dict keyed by evidence_id")
        changed = 0
        for evidence_id, payload in records.items():
            if not isinstance(evidence_id, str) or not evidence_id.strip():
                raise ValueError("evidence_id must be a non-empty string")
            if not isinstance(payload, dict) or payload.get("evidence_id") != evidence_id:
                raise ValueError(f"evidence payload does not match its identity: {evidence_id}")
            encoded = _canonical(payload)
            checksum = self._evidence_checksum(payload)
            existing = self._db.execute(
                "SELECT payload,checksum,recorded_seq FROM evidence_records "
                "WHERE cycle_id=? AND evidence_id=?", (cycle_id, evidence_id)).fetchone()
            if existing is None:
                event = self._append_tx(cycle_id, "evidence_recorded",
                                        {"evidence_id": evidence_id, "checksum": checksum})
                self._db.execute(
                    "INSERT INTO evidence_records"
                    "(cycle_id,evidence_id,payload,checksum,recorded_seq,updated_at) "
                    "VALUES(?,?,?,?,?,?)",
                    (cycle_id, evidence_id, encoded, checksum, event["seq"], time.time()))
                changed += 1
                continue
            old_encoded, old_checksum, recorded_seq = existing
            if old_encoded == encoded and old_checksum == checksum:
                continue
            old_payload = _loads_strict(old_encoded)
            self._validate_evidence_transition(
                evidence_id, old_payload.get("status"), payload.get("status"))
            event = self._append_tx(cycle_id, "evidence_updated", {
                "evidence_id": evidence_id,
                "checksum": checksum,
                "previous_checksum": old_checksum,
                "status_from": old_payload.get("status"),
                "status_to": payload.get("status"),
            })
            self._db.execute(
                "UPDATE evidence_records SET payload=?,checksum=?,updated_at=? "
                "WHERE cycle_id=? AND evidence_id=? AND recorded_seq=?",
                (encoded, checksum, time.time(), cycle_id, evidence_id, recorded_seq))
            changed += 1
        return changed

    def save_evidence(self, cycle_id: str, records: dict) -> dict:
        """Durably record evidence for one cycle; idempotent for equal content."""
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ValueError("cycle_id must be non-empty")
        with self._db:
            self._begin_write()
            self.verify()
            inserted = self._append_evidence_tx(cycle_id, records)
        return {"cycle_id": cycle_id, "recorded": inserted,
                "evidence_ids": sorted(records)}

    def load_evidence(self, cycle_id: str) -> dict:
        """Return the durable evidence view for a cycle, keyed by evidence_id."""
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ValueError("cycle_id must be non-empty")
        rows = self._db.execute(
            "SELECT evidence_id,payload,checksum FROM evidence_records "
            "WHERE cycle_id=? ORDER BY evidence_id", (cycle_id,)).fetchall()
        result = {}
        for evidence_id, encoded, checksum in rows:
            payload = _loads_strict(encoded)
            if payload.get("evidence_id") != evidence_id:
                raise IntegrityError(f"durable evidence identity mismatch: {evidence_id}")
            if self._evidence_checksum(payload) != checksum:
                raise IntegrityError(f"durable evidence checksum mismatch: {evidence_id}")
            result[evidence_id] = payload
        return result

    def checkpoint_generation(self, cycle_id: str) -> Optional[int]:
        """Return the current durable checkpoint generation, or None if absent."""
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ValueError("cycle_id must be non-empty")
        row = self._db.execute(
            "SELECT generation FROM runtime_checkpoints WHERE cycle_id=?", (cycle_id,)).fetchone()
        return row[0] if row else None

    def save_runtime_checkpoint(self, cycle_id: str, *, checkpoint: dict,
                                revision: int, extras: Optional[dict] = None,
                                evidence: Optional[dict] = None,
                                expected_generation: Optional[int] = None,
                                expect_absent: bool = False,
                                legacy_checkpoint: bool = True) -> dict:
        """Atomically persist evidence, the legacy anchor and the runtime checkpoint.

        Everything happens under one ``BEGIN IMMEDIATE`` transaction: the
        journal markers for new evidence, the per-cycle anchor row, the durable
        evidence rows and the runtime checkpoint. A crash therefore cannot leave
        a checkpoint that describes evidence the store never received, or the
        reverse.

        ``expected_generation`` enables compare-and-swap: when it is not None the
        stored generation must match exactly, otherwise :class:`CheckpointConflict`
        is raised and nothing is written. This is what stops concurrent runtime
        instances from clobbering each other's state.
        """
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ValueError("cycle_id must be non-empty")
        if not isinstance(checkpoint, dict):
            raise TypeError("checkpoint must be a dict")
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
            raise ValueError("revision must be a non-negative integer")
        if extras is not None and not isinstance(extras, dict):
            raise TypeError("extras must be a dict or None")
        if evidence is not None and not isinstance(evidence, dict):
            raise TypeError("evidence must be a dict or None")
        if (expected_generation is not None
                and (isinstance(expected_generation, bool)
                     or not isinstance(expected_generation, int)
                     or expected_generation < 0)):
            raise ValueError("expected_generation must be a non-negative integer or None")
        if checkpoint.get("cycle_id") != cycle_id:
            raise ValueError("checkpoint identity must match the cycle being saved")
        payload = {"checkpoint": checkpoint, "revision": revision, "extras": extras or {}}
        with self._db:
            self._begin_write()
            self.verify()
            row = self._db.execute(
                "SELECT generation FROM runtime_checkpoints WHERE cycle_id=?",
                (cycle_id,)).fetchone()
            current = row[0] if row else None
            if expect_absent and current is not None:
                raise CheckpointConflict(
                    f"a durable checkpoint for {cycle_id} already exists (generation {current})")
            if expected_generation is not None and current != expected_generation:
                raise CheckpointConflict(
                    f"durable checkpoint generation for {cycle_id} is {current}, "
                    f"expected {expected_generation}")
            recorded = self._append_evidence_tx(cycle_id, evidence or {})
            anchor = self._db.execute(
                "SELECT seq,event_hash FROM events WHERE cycle_id=? "
                "ORDER BY seq DESC LIMIT 1", (cycle_id,)).fetchone()
            journal_seq, event_hash = anchor if anchor else (0, self.GENESIS)
            if legacy_checkpoint:
                # The legacy checkpoint table drives RecoveryManager replay; it
                # must point at the same anchor as the runtime checkpoint.
                self._db.execute(
                    "INSERT INTO checkpoints(cycle_id,seq,payload,event_hash) VALUES(?,?,?,?) "
                    "ON CONFLICT(cycle_id) DO UPDATE SET seq=excluded.seq,"
                    "payload=excluded.payload,event_hash=excluded.event_hash",
                    (cycle_id, journal_seq, _canonical(checkpoint), event_hash))
            checksum = self._checkpoint_checksum(payload, journal_seq)
            generation = (current or 0) + 1
            self._db.execute(
                "INSERT INTO runtime_checkpoints"
                "(cycle_id,journal_seq,payload,checksum,updated_at,generation) "
                "VALUES(?,?,?,?,?,?) ON CONFLICT(cycle_id) DO UPDATE SET "
                "journal_seq=excluded.journal_seq,payload=excluded.payload,"
                "checksum=excluded.checksum,updated_at=excluded.updated_at,"
                "generation=excluded.generation",
                (cycle_id, journal_seq, _canonical(payload), checksum, time.time(), generation),
            )
        return {"cycle_id": cycle_id, "journal_seq": journal_seq,
                "payload": payload, "checksum": checksum,
                "generation": generation, "evidence_recorded": recorded}

    def load_runtime_checkpoint(self, cycle_id: str) -> Optional[dict]:
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ValueError("cycle_id must be non-empty")
        self.verify()
        row = self._db.execute(
            "SELECT journal_seq,payload,checksum,generation FROM runtime_checkpoints "
            "WHERE cycle_id=?", (cycle_id,),
        ).fetchone()
        if row is None:
            return None
        journal_seq, encoded, checksum, generation = row
        payload = _loads_strict(encoded)
        if not isinstance(payload, dict) or not isinstance(payload.get("checkpoint"), dict):
            raise IntegrityError("runtime checkpoint payload is malformed")
        if payload.get("checkpoint", {}).get("cycle_id") != cycle_id:
            raise IntegrityError("runtime checkpoint identity mismatch")
        if self._checkpoint_checksum(payload, journal_seq) != checksum:
            raise IntegrityError("runtime checkpoint checksum mismatch")
        latest = self._db.execute(
            "SELECT seq,cycle_id FROM events WHERE seq=?", (journal_seq,)
        ).fetchone() if journal_seq else None
        if journal_seq and (latest is None or latest[1] != cycle_id):
            raise IntegrityError("runtime checkpoint anchor is not a same-cycle event")
        return {"cycle_id": cycle_id, "journal_seq": journal_seq,
                "payload": payload, "checksum": checksum, "generation": generation}

