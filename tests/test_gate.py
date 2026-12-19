import json
import shutil

import pytest

from checkmate_agents.cli import main
from checkmate_agents.engine import start_run
from checkmate_agents.gate import GateError, approval_status, approve, release, send_back, stop
from checkmate_agents.state import run_state

from .conftest import DEMO


def test_approval_records_hashes_and_ledger_head(ws):
    run_id = start_run(ws, DEMO)
    rec = approve(ws, run_id, "Smith")
    scope = ws.packet_dir(run_id) / "scope.json"
    from checkmate_agents.hashing import sha256_bytes

    assert rec["artifacts"] == {"scope.json": sha256_bytes(scope.read_bytes())}
    assert rec["approver"] == "Smith"
    assert rec["ledger_head"]["seq"] > 0
    assert (ws.runs / run_id / "approval.json").exists()
    assert approval_status(ws, run_id).state == "valid"


def test_edit_after_approval_voids_and_blocks_release(ws):
    run_id = start_run(ws, DEMO)
    approve(ws, run_id, "Smith")
    scope = ws.packet_dir(run_id) / "scope.json"
    original = scope.read_text()
    scope.write_text(original.replace("within 30 days", "within 60 days", 1))

    status = approval_status(ws, run_id)
    assert status.state == "void" and status.changed == ["scope.json"]
    with pytest.raises(GateError, match="VOID"):
        release(ws, run_id)
    kinds = [e.kind for e in ws.ledger.events(run_id)]
    assert kinds.count("approval_voided") == 1

    scope.write_text(original)  # putting the old bytes back does not restore it
    assert approval_status(ws, run_id).state == "void"


def test_release_after_valid_approval(ws):
    run_id = start_run(ws, DEMO)
    approve(ws, run_id, "Smith")
    rec = release(ws, run_id)
    assert "scope.json" in rec["artifacts"]
    assert run_state(ws.ledger, run_id).status == "released"


def test_cannot_approve_a_packet_edited_before_approval(ws):
    run_id = start_run(ws, DEMO)
    scope = ws.packet_dir(run_id) / "scope.json"
    scope.write_text(scope.read_text() + " ")
    with pytest.raises(GateError, match="differ from what the checker judged"):
        approve(ws, run_id, "Smith")


def test_ledger_rewrite_caught_by_external_record(ws):
    run_id = start_run(ws, DEMO)
    approve(ws, run_id, "Smith")
    anchor = ws.runs / run_id / "approval.json"
    data = json.loads(anchor.read_text())
    data["approval_event"]["hash"] = "f" * 64
    anchor.write_text(json.dumps(data))
    assert approval_status(ws, run_id).state == "void"


def test_stop_blocks_further_work(ws):
    run_id = start_run(ws, DEMO)
    stop(ws, run_id, "Smith", "brief withdrawn")
    assert run_state(ws.ledger, run_id).status == "stopped"
    with pytest.raises(GateError):
        approve(ws, run_id, "Smith")
    with pytest.raises(GateError):
        send_back(ws, run_id, "scope", "add data retention", "Smith")


def test_person_send_back_reaches_owner_with_note(ws, make_scenario, demo_replies):
    scenario = make_scenario(
        {
            "scope-owner": [demo_replies["bad"], demo_replies["good"], demo_replies["good"]],
            "scope-checker": [None, demo_replies["pass"], demo_replies["pass"]],
        }
    )
    run_id = start_run(ws, scenario)
    outcome = send_back(ws, run_id, "scope", "add data retention", "Smith")
    assert outcome == "passed"
    submitted = [e for e in ws.ledger.events(run_id) if e.kind == "owner_submitted"]
    assert [e.attempt for e in submitted] == [1, 2, 3]
    assert run_state(ws.ledger, run_id).status == "awaiting review"


def test_person_send_back_starts_fresh_rework_rounds(ws, make_scenario, demo_replies):
    """Decision: a person's note changes the brief, so the checker gets the full rework
    allowance again rather than escalating on the first send-back."""
    scenario = make_scenario(
        {"scope-owner": [demo_replies["bad"]] * 6, "scope-checker": [None] * 6}
    )
    run_id = start_run(ws, scenario)
    assert run_state(ws.ledger, run_id).tasks["scope"].status == "escalated"
    send_back(ws, run_id, "scope", "add data retention", "Smith")
    assert run_state(ws.ledger, run_id).tasks["scope"].status == "escalated"
    submitted = [e.attempt for e in ws.ledger.events(run_id) if e.kind == "owner_submitted"]
    assert submitted == [1, 2, 3, 4, 5, 6]  # three tries before, three fresh tries after


def test_live_run_is_never_sent_back_on_replay(ws, make_scenario, demo_replies):
    from checkmate_agents.engine import load_scenario, replay_roster
    from checkmate_agents.roster import LIVE, Roster

    scenario = make_scenario(
        {
            "scope-owner": [demo_replies["bad"], demo_replies["good"], demo_replies["good"]],
            "scope-checker": [None, demo_replies["pass"], demo_replies["pass"]],
        }
    )
    sc = load_scenario(scenario)
    calls = []

    class Counting:
        def __init__(self, inner):
            self.inner = inner
            self.family = inner.family

        def __getattr__(self, name):
            return getattr(self.inner, name)

        def complete(self, *a, **kw):
            calls.append(self.family)
            return self.inner.complete(*a, **kw)

    live = Roster(LIVE, {f: Counting(m) for f, m in replay_roster(sc).models.items()})
    run_id = start_run(ws, scenario, roster=live)
    assert run_state(ws.ledger, run_id).mode == "live"
    before = len(ws.ledger.events(run_id))
    with pytest.raises(GateError, match="live models"):
        send_back(ws, run_id, "scope", "add data retention", "Smith")
    assert len(ws.ledger.events(run_id)) == before  # refused before anything was written
    calls.clear()
    assert send_back(ws, run_id, "scope", "add data retention", "Smith", roster=live) == "passed"
    assert calls, "the rerun used the live models it was given"


def test_cli_end_to_end(tmp_path, capsys):
    work = tmp_path / "w"
    work.mkdir()
    assert main(["--workdir", str(work), "run", str(DEMO)]) == 0
    out = capsys.readouterr().out
    assert "UNTRACED_REQUIREMENT" in out and "REQ-04" in out and "PASS" in out
    assert main(["--workdir", str(work), "review", "run-0001", "--approve", "--as", "Smith"]) == 0
    assert main(["--workdir", str(work), "status", "run-0001"]) == 0
    scope = work / "runs" / "run-0001" / "packet" / "scope.json"
    scope.write_text(scope.read_text().replace("29 days", "20 days"))
    assert main(["--workdir", str(work), "status", "run-0001"]) == 1
    assert "VOID" in capsys.readouterr().out
    assert main(["--workdir", str(work), "release", "run-0001"]) == 2
    assert main(["--workdir", str(work), "verify"]) == 0
    shutil.rmtree(work)
