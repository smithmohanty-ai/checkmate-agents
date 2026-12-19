"""The eval harness on recorded replies: no keys, no network."""

import json
import os
from pathlib import Path

from checkmate_agents import evaluation as ev
from checkmate_agents.checker import ScopeChecker
from checkmate_agents.cli import main
from checkmate_agents.engine import start_run

ROOT = Path(__file__).parent.parent
EVAL_SET = ROOT / "evals" / "briefs"


def test_eval_set_has_ten_briefs_half_seeded():
    golds = [ev.Gold.load(f) for f in ev.brief_dirs(EVAL_SET)]
    assert len(golds) == 10
    assert sum(1 for g in golds if g.defect) == 5


def test_replay_checker_suite_passes_the_gate():
    r = ev.checker_suite(EVAL_SET, lambda f: ev.replay_roster(f).model("family-b"))
    assert r.passed, r.failures
    assert r.metrics["catch_rate"] == 1.0
    assert r.metrics["false_send_back_rate"] == 0.0


def test_rubber_stamp_checker_fails_the_gate():
    """A checker that passes everything only catches what the deterministic
    checks catch (3 of 5), so the gate must fail."""
    r = ev.checker_suite(EVAL_SET, lambda f: ev.StubModel())
    assert r.passed is False
    assert r.metrics["catch_rate"] == 0.6
    missed = {row.brief for row in r.rows if row.outcome == "missed"}
    assert missed == {"b09", "b10"}


def test_loop_beats_single_pass_baseline_on_replay():
    loop = ev.loop_suite(EVAL_SET, ev.replay_roster)
    base = ev.baseline_suite(EVAL_SET, lambda f: ev.replay_roster(f).model("family-a"))
    assert loop.metrics["accepted_with_defect"] == 0
    assert base.metrics["accepted_with_defect"] == 5
    assert loop.metrics["rework_loops"] == 5


def _check(folder: Path):
    brief = (folder / "brief.md").read_text()
    first = json.loads((folder / "replies/scope-owner/attempt-1.json").read_text())
    checker = ScopeChecker("scope-checker", ev.StubModel())
    res = checker.check(brief, json.dumps(first["reply"]), attempt=1)
    return {f.code for f in res.findings}


def test_contradictory_scope_has_no_false_positive_on_clean_briefs():
    for folder in ev.brief_dirs(EVAL_SET):
        if ev.Gold.load(folder).defect:
            continue
        assert "CONTRADICTORY_SCOPE" not in _check(folder), folder.name


def test_contradictory_scope_caught_on_b07():
    assert "CONTRADICTORY_SCOPE" in _check(EVAL_SET / "b07")


def test_context_over_budget_escalates_without_a_call(ws, make_scenario):
    scenario = make_scenario(brief_extra="filler " * 40_000)
    run_id = start_run(ws, scenario)
    events = list(ws.ledger.events(run_id))
    esc = [e for e in events if e.kind == "task_escalated"]
    assert esc and "context over budget" in esc[0].payload["reason"]
    assert not [e for e in events if e.kind == "owner_submitted"]


def test_eval_cli_writes_results_and_exits_zero(tmp_path):
    code = main(["eval", "--set", str(EVAL_SET), "--out", str(tmp_path)])
    assert code == 0
    md = next(tmp_path.glob("*.md")).read_text()
    assert "check the harness, not a model" in md
    assert json.loads(next(tmp_path.glob("*.json")).read_text())


def test_eval_cli_live_without_keys_fails_cleanly(tmp_path, monkeypatch, capsys):
    for k in list(os.environ):
        if k.startswith("CHECKMATE_FAMILY_"):
            monkeypatch.delenv(k)
    code = main(["eval", "--live", "--set", str(EVAL_SET), "--out", str(tmp_path)])
    assert code != 0
    out = capsys.readouterr()
    assert "CHECKMATE_FAMILY_A_" in out.err + out.out
