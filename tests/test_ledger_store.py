import json
import sqlite3

import pytest

from checkmate_agents.ledger import Ledger
from checkmate_agents.models import ModelRequest, ReplayMissing, ReplayModel
from checkmate_agents.store import ArtifactCorrupted, ArtifactStore


def fill(ledger: Ledger, n: int = 5) -> None:
    for i in range(n):
        ledger.append("run-1", "step", {"i": i}, task="scope", attempt=1)


def test_chain_verifies(tmp_path):
    with Ledger(tmp_path / "l.db") as ledger:
        fill(ledger)
        result = ledger.verify()
    assert result.ok and result.events_checked == 5


def test_update_and_delete_refused(tmp_path):
    with Ledger(tmp_path / "l.db") as ledger:
        fill(ledger)
        db = sqlite3.connect(ledger.path)
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE events SET payload = '{}' WHERE seq = 2")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM events WHERE seq = 2")


def _tamper(path, sql):
    db = sqlite3.connect(path)
    db.executescript("DROP TRIGGER events_no_update; DROP TRIGGER events_no_delete;" + sql)
    db.commit()
    db.close()


def test_edited_event_caught_at_exact_seq(tmp_path):
    path = tmp_path / "l.db"
    with Ledger(path) as ledger:
        fill(ledger)
    _tamper(path, "UPDATE events SET payload = '{\"i\":99}' WHERE seq = 3;")
    with Ledger(path) as ledger:
        result = ledger.verify()
    assert not result.ok and result.bad_seq == 3


def test_deleted_event_caught(tmp_path):
    path = tmp_path / "l.db"
    with Ledger(path) as ledger:
        fill(ledger)
    _tamper(path, "DELETE FROM events WHERE seq = 2;")
    with Ledger(path) as ledger:
        result = ledger.verify()
    assert not result.ok and result.bad_seq == 3


def test_store_round_trip_and_dedupe(tmp_path):
    store = ArtifactStore(tmp_path / "a")
    h1 = store.put_text("hello")
    h2 = store.put_text("hello")
    assert h1 == h2 and store.get_text(h1) == "hello"


def test_store_detects_corruption(tmp_path):
    store = ArtifactStore(tmp_path / "a")
    digest = store.put_text("hello")
    (tmp_path / "a" / digest[:2] / digest).write_text("hellO")
    with pytest.raises(ArtifactCorrupted):
        store.get(digest)


def test_replay_model_serves_fixture(tmp_path):
    agent_dir = tmp_path / "scope-owner"
    agent_dir.mkdir()
    (agent_dir / "attempt-1.json").write_text(
        json.dumps({"reply": {"a": 1}, "usage": {"input_tokens": 10, "cost_usd": 0.01}})
    )
    model = ReplayModel(tmp_path, family="family-a")
    reply = model.complete(ModelRequest("scope-owner", "scope", 1, "", ""))
    assert json.loads(reply.text) == {"a": 1}
    assert reply.input_tokens == 10
    with pytest.raises(ReplayMissing):
        model.complete(ModelRequest("scope-owner", "scope", 2, "", ""))
