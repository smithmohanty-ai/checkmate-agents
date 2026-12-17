"""Append-only, hash-chained event ledger in SQLite.

Each event stores the hash of the event before it, so editing, deleting or
reordering any event breaks the chain from that point on. Triggers refuse
UPDATE and DELETE through SQLite; `verify` catches changes made around them.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from checkmate_agents.hashing import canonical_json, sha256_text

GENESIS = "0" * 64

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    seq       INTEGER PRIMARY KEY,
    ts        TEXT NOT NULL,
    run_id    TEXT NOT NULL,
    task      TEXT,
    attempt   INTEGER,
    kind      TEXT NOT NULL,
    payload   TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    hash      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_run ON events(run_id, seq);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'ledger is append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'ledger is append-only'); END;
"""


@dataclass(frozen=True)
class Event:
    seq: int
    ts: str
    run_id: str
    task: str | None
    attempt: int | None
    kind: str
    payload: dict[str, Any]
    prev_hash: str
    hash: str


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    events_checked: int
    bad_seq: int | None = None
    reason: str | None = None


def _event_hash(
    prev_hash: str,
    seq: int,
    ts: str,
    run_id: str,
    task: str | None,
    attempt: int | None,
    kind: str,
    payload_json: str,
) -> str:
    body = canonical_json(
        {
            "seq": seq,
            "ts": ts,
            "run_id": run_id,
            "task": task,
            "attempt": attempt,
            "kind": kind,
            "payload": payload_json,
        }
    )
    return sha256_text(prev_hash + "|" + body)


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class Ledger:
    def __init__(self, path: str | Path, clock: Callable[[], str] = _utc_now):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path)
        self._db.executescript(_SCHEMA)
        self._clock = clock

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> Ledger:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def append(
        self,
        run_id: str,
        kind: str,
        payload: dict[str, Any] | None = None,
        *,
        task: str | None = None,
        attempt: int | None = None,
    ) -> Event:
        payload_json = canonical_json(payload or {})
        with self._db:
            row = self._db.execute(
                "SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            seq, prev = (row[0] + 1, row[1]) if row else (1, GENESIS)
            ts = self._clock()
            digest = _event_hash(prev, seq, ts, run_id, task, attempt, kind, payload_json)
            self._db.execute(
                "INSERT INTO events"
                " (seq, ts, run_id, task, attempt, kind, payload, prev_hash, hash)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (seq, ts, run_id, task, attempt, kind, payload_json, prev, digest),
            )
        return Event(seq, ts, run_id, task, attempt, kind, json.loads(payload_json), prev, digest)

    def _rows(self, run_id: str | None = None) -> Iterator[tuple]:
        sql = "SELECT seq, ts, run_id, task, attempt, kind, payload, prev_hash, hash FROM events"
        args: tuple = ()
        if run_id is not None:
            sql += " WHERE run_id = ?"
            args = (run_id,)
        yield from self._db.execute(sql + " ORDER BY seq", args)

    def events(self, run_id: str | None = None) -> list[Event]:
        return [
            Event(s, ts, r, t, a, k, json.loads(p), ph, h)
            for (s, ts, r, t, a, k, p, ph, h) in self._rows(run_id)
        ]

    def runs(self) -> list[str]:
        rows = self._db.execute("SELECT run_id, MIN(seq) FROM events GROUP BY run_id ORDER BY 2")
        return [r[0] for r in rows]

    def verify(self) -> VerifyResult:
        prev = GENESIS
        expected_seq = 1
        count = 0
        for seq, ts, run_id, task, attempt, kind, payload, prev_hash, digest in self._rows():
            count += 1
            if seq != expected_seq:
                return VerifyResult(False, count, seq, f"gap: expected event {expected_seq}")
            if prev_hash != prev:
                return VerifyResult(False, count, seq, "previous-hash link broken")
            if _event_hash(prev, seq, ts, run_id, task, attempt, kind, payload) != digest:
                return VerifyResult(False, count, seq, "event content does not match its hash")
            prev = digest
            expected_seq += 1
        return VerifyResult(True, count)
