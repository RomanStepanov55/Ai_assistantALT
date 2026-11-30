"""SQLite event journal and checkpoint persistence foundation (local-only)."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any, Dict, Optional


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class IntegrityError(ValueError):
    pass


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
        self._db.commit()

    @staticmethod
    def _hash(seq: int, cycle_id: str, event_type: str, payload: str, prev_hash: str) -> str:
        data = _canonical({"seq": seq, "cycle_id": cycle_id, "event_type": event_type,
                           "payload": payload, "prev_hash": prev_hash})
        return hashlib.sha256(data.encode("utf-8")).hexdigest()

    def append(self, cycle_id: str, event_type: str, payload: dict) -> dict:
        if not isinstance(cycle_id, str) or not cycle_id.strip():
            raise ValueError("cycle_id must be non-empty")
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("event_type must be non-empty")
        if not isinstance(payload, dict):
            raise TypeError("payload must be a dict")
        encoded = _canonical(payload)
        with self._db:
            row = self._db.execute("SELECT seq,event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            prev_hash = row[1] if row else self.GENESIS
            seq = (row[0] + 1) if row else 1
            event_hash = self._hash(seq, cycle_id, event_type, encoded, prev_hash)
            self._db.execute("INSERT INTO events(cycle_id,event_type,payload,prev_hash,event_hash) VALUES(?,?,?,?,?)",
                             (cycle_id, event_type, encoded, prev_hash, event_hash))
        return {"seq": seq, "cycle_id": cycle_id, "event_type": event_type,
                "payload": json.loads(encoded), "prev_hash": prev_hash, "event_hash": event_hash}

    def events(self, *, cycle_id: Optional[str] = None, after_seq: int = 0) -> list:
        if isinstance(after_seq, bool) or not isinstance(after_seq, int) or after_seq < 0:
            raise ValueError("after_seq must be a non-negative integer")
        if cycle_id is not None and (not isinstance(cycle_id, str) or not cycle_id.strip()):
            raise ValueError("cycle_id must be non-empty or None")
        if cycle_id is None:
            rows = self._db.execute("SELECT seq,cycle_id,event_type,payload,prev_hash,event_hash FROM events WHERE seq>? ORDER BY seq", (after_seq,)).fetchall()
        else:
            rows = self._db.execute("SELECT seq,cycle_id,event_type,payload,prev_hash,event_hash FROM events WHERE cycle_id=? AND seq>? ORDER BY seq", (cycle_id, after_seq)).fetchall()
        return [{"seq": r[0], "cycle_id": r[1], "event_type": r[2], "payload": json.loads(r[3]),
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
        self.verify()
        encoded = _canonical(payload)
        row = self._db.execute("SELECT seq,event_hash FROM events WHERE cycle_id=? ORDER BY seq DESC LIMIT 1", (cycle_id,)).fetchone()
        seq, event_hash = row if row else (0, self.GENESIS)
        with self._db:
            self._db.execute("INSERT INTO checkpoints(cycle_id,seq,payload,event_hash) VALUES(?,?,?,?) ON CONFLICT(cycle_id) DO UPDATE SET seq=excluded.seq,payload=excluded.payload,event_hash=excluded.event_hash",
                             (cycle_id, seq, encoded, event_hash))
        return {"cycle_id": cycle_id, "seq": seq, "payload": json.loads(encoded), "event_hash": event_hash}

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
        return {"cycle_id": cycle_id, "seq": seq, "payload": json.loads(encoded), "event_hash": event_hash}

    def close(self) -> None:
        self._db.close()
