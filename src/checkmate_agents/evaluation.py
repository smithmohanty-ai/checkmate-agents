"""Eval runner for the 10-brief set: checker catch rate, the full loop, and a baseline.

Three suites, all on the same briefs (`evals/briefs/<id>/`):

- checker: the checker alone judges each brief's recorded first scope. Five carry one
  seeded defect, five are clean. Measures catch rate and false send-back rate.
- loop: the full owner/checker loop on each brief. Each accepted packet is graded
  against the brief's gold file. Measures escaped defects, rework loops, cost and
  latency per accepted packet.
- baseline: one owner call per brief, no checker, graded the same way.

`--checker-family same` runs the checker on the owner's model family (the ablation).

With recorded replies every number is fixed by the fixtures; that run proves the
harness, not the models. Live numbers need `--live` and two configured families.
"""

from __future__ import annotations

import json
import re
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import yaml

from checkmate_agents.artifacts import ArtifactParseError, ScopeArtifact, parse_reply
from checkmate_agents.checker import ScopeChecker, Verdict, deterministic_scope_checks
from checkmate_agents.engine import Workspace, load_scenario, start_run
from checkmate_agents.models import Model, ModelReply, ModelRequest, ReplayModel
from checkmate_agents.state import run_state

THRESHOLDS = {"catch_rate_min": 0.90, "false_send_back_max": 0.10, "cost_per_packet_max": 0.50}


@dataclass
class Gold:
    id: str
    title: str
    defect: str | None
    case: str
    expect_codes: list[str]
    must_cover: list[str]
    out_of_scope: list[str]

    @classmethod
    def load(cls, folder: Path) -> Gold:
        return cls(**yaml.safe_load((folder / "gold.yaml").read_text()))


def brief_dirs(eval_set: Path) -> list[Path]:
    found = sorted(p for p in Path(eval_set).iterdir() if (p / "gold.yaml").exists())
    if not found:
        raise FileNotFoundError(f"no briefs with gold.yaml in {eval_set}")
    return found


def grade(gold: Gold, brief: str, artifact_text: str) -> list[str]:
    """Defects left in an artifact, judged with the gold file (which no agent sees)."""
    try:
        artifact = parse_reply("scope", artifact_text)
    except ArtifactParseError as exc:
        return [f"SCHEMA: {exc}"]
    assert isinstance(artifact, ScopeArtifact)
    left = [
        f"{f.code}: {f.detail}" for f in deterministic_scope_checks(brief, artifact) if f.blocking
    ]
    covered = " ".join(r.text for r in artifact.requirements).lower()
    for key in gold.must_cover:
        if key.lower() not in covered:
            left.append(f'MISSING_CONSTRAINT: no requirement mentions "{key}"')
    return left


# ---- models ----------------------------------------------------------------------


@dataclass
class StubModel:
    """Answers every rubric request with one fixed verdict. Used to prove that a
    rubber-stamp checker fails the eval gate."""

    family: str = "stub"
    name: str = "always-pass"
    verdict: str = "pass"

    def complete(self, request: ModelRequest) -> ModelReply:
        return ModelReply(json.dumps({"verdict": self.verdict, "findings": []}))


def replay_models(folder: Path) -> dict[str, Model]:
    return {f: ReplayModel(folder / "replies", family=f) for f in ("family-a", "family-b")}


# ---- results -----------------------------------------------------------------------


@dataclass
class Row:
    brief: str
    defect: str | None
    case: str
    outcome: str
    detail: str = ""
    loops: int = 0
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0


@dataclass
class SuiteResult:
    suite: str
    mode: str
    checker_family: str
    rows: list[Row] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    passed: bool | None = None
    failures: list[str] = field(default_factory=list)


def _usage_rows(rows: list[Row]) -> dict:
    return {
        "calls": sum(r.calls for r in rows),
        "input_tokens": sum(r.input_tokens for r in rows),
        "output_tokens": sum(r.output_tokens for r in rows),
        "cost_usd": round(sum(r.cost_usd for r in rows), 6),
        "latency_ms": sum(r.latency_ms for r in rows),
    }


# ---- suites ------------------------------------------------------------------------


def checker_suite(
    eval_set: Path,
    checker_for,
    mode: str = "replay",
    checker_family: str = "cross",
) -> SuiteResult:
    """`checker_for(folder) -> Model` gives the rubric model for one brief."""
    res = SuiteResult("checker", mode, checker_family)
    for folder in brief_dirs(eval_set):
        gold = Gold.load(folder)
        brief = (folder / "brief.md").read_text()
        candidate = json.loads((folder / "replies/scope-owner/attempt-1.json").read_text())
        text = json.dumps(candidate["reply"], indent=2)
        result = ScopeChecker("scope-checker", checker_for(folder)).check(brief, text, attempt=1)
        codes = sorted({f.code for f in result.findings if f.blocking})
        r = result.reply
        if gold.defect:
            caught = result.verdict != Verdict.PASS
            outcome = "caught" if caught else "missed"
        else:
            outcome = "passed" if result.verdict == Verdict.PASS else "false send-back"
        res.rows.append(
            Row(
                gold.id,
                gold.defect,
                gold.case,
                outcome,
                f"{result.verdict.value} {','.join(codes)}".strip(),
                calls=1 if r else 0,
                input_tokens=r.input_tokens if r else 0,
                output_tokens=r.output_tokens if r else 0,
                cost_usd=r.cost_usd if r else 0.0,
                latency_ms=r.latency_ms if r else 0,
            )
        )
    defects = [r for r in res.rows if r.defect]
    clean = [r for r in res.rows if not r.defect]
    catch = sum(r.outcome == "caught" for r in defects) / len(defects) if defects else 1.0
    false_sb = sum(r.outcome == "false send-back" for r in clean) / len(clean) if clean else 0.0
    res.metrics = {
        "briefs": len(res.rows),
        "catch_rate": round(catch, 3),
        "false_send_back_rate": round(false_sb, 3),
        **_usage_rows(res.rows),
    }
    if catch < THRESHOLDS["catch_rate_min"]:
        missed = ", ".join(f"{r.brief} ({r.defect})" for r in defects if r.outcome == "missed")
        res.failures.append(f"catch rate {catch:.0%} under 90%: missed {missed}")
    if false_sb > THRESHOLDS["false_send_back_max"]:
        res.failures.append(f"false send-back rate {false_sb:.0%} over 10%")
    res.passed = not res.failures
    return res


def loop_suite(eval_set: Path, models_for_brief, mode: str = "replay") -> SuiteResult:
    """Full owner/checker loop per brief; each accepted packet is graded."""
    res = SuiteResult("loop", mode, "cross")
    with tempfile.TemporaryDirectory() as tmp:
        for folder in brief_dirs(eval_set):
            gold = Gold.load(folder)
            ws = Workspace(Path(tmp) / gold.id)
            try:
                run_id = start_run(ws, folder, models=models_for_brief(folder))
                st = run_state(ws.ledger, run_id)
                task = st.tasks["scope"]
                left: list[str] = []
                if task.status == "passed" and task.artifact:
                    left = grade(
                        gold, load_scenario(folder).brief, ws.store.get_text(task.artifact)
                    )
                    outcome = "accepted, clean" if not left else "accepted with defect"
                else:
                    outcome = f"not accepted ({task.status})"
                res.rows.append(
                    Row(
                        gold.id,
                        gold.defect,
                        gold.case,
                        outcome,
                        "; ".join(left),
                        loops=max(task.attempts - 1, 0),
                        calls=st.model_calls,
                        input_tokens=st.input_tokens,
                        output_tokens=st.output_tokens,
                        cost_usd=round(st.cost_usd, 6),
                        latency_ms=st.latency_ms,
                    )
                )
            finally:
                ws.close()
    _packet_metrics(res)
    return res


def baseline_suite(eval_set: Path, owner_for, mode: str = "replay") -> SuiteResult:
    """One owner call per brief, no checker, no rework: what a single agent ships."""
    from checkmate_agents.engine import _owner_message, _owner_prompt

    res = SuiteResult("baseline", mode, "none")
    for folder in brief_dirs(eval_set):
        gold = Gold.load(folder)
        brief = load_scenario(folder).brief
        request = ModelRequest(
            "scope-owner", "scope", 1, _owner_prompt("scope"), _owner_message(brief, [], None)
        )
        try:
            reply = owner_for(folder).complete(request)
        except Exception as exc:
            res.rows.append(Row(gold.id, gold.defect, gold.case, "no packet", str(exc)))
            continue
        left = grade(gold, brief, reply.text)
        res.rows.append(
            Row(
                gold.id,
                gold.defect,
                gold.case,
                "accepted, clean" if not left else "accepted with defect",
                "; ".join(left),
                calls=1,
                input_tokens=reply.input_tokens,
                output_tokens=reply.output_tokens,
                cost_usd=reply.cost_usd,
                latency_ms=reply.latency_ms,
            )
        )
    _packet_metrics(res)
    return res


def _packet_metrics(res: SuiteResult) -> None:
    accepted = [r for r in res.rows if r.outcome.startswith("accepted")]
    escaped = [r for r in accepted if r.outcome == "accepted with defect"]
    usage = _usage_rows(res.rows)
    n = len(accepted)
    res.metrics = {
        "briefs": len(res.rows),
        "accepted": n,
        "accepted_with_defect": len(escaped),
        "escape_rate": round(len(escaped) / n, 3) if n else None,
        "rework_loops": sum(r.loops for r in res.rows),
        **usage,
        "cost_per_accepted_packet": round(usage["cost_usd"] / n, 6) if n else None,
        "seconds_per_accepted_packet": round(usage["latency_ms"] / 1000 / n, 2) if n else None,
    }
    cpp = res.metrics["cost_per_accepted_packet"]
    if res.mode == "live" and cpp is not None and cpp > THRESHOLDS["cost_per_packet_max"]:
        res.failures.append(f"cost per accepted packet ${cpp:.3f} over $0.50")
    res.passed = not res.failures


# ---- output ------------------------------------------------------------------------


def to_markdown(results: list[SuiteResult]) -> str:
    out = [f"# Eval results ({datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')})", ""]
    for r in results:
        head = f"## {r.suite} · {r.mode}"
        if r.suite == "checker":
            head += f" · checker family: {r.checker_family}"
        out += [head, ""]
        if r.mode == "replay":
            out += [
                "_Recorded replies: these numbers check the harness, not a model._",
                "",
            ]
        out += ["| Metric | Value |", "| --- | --- |"]
        out += [f"| {k} | {v} |" for k, v in r.metrics.items()]
        out += ["", "| Brief | Case | Seeded defect | Outcome | Detail | Loops | $ | s |"]
        out += ["| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for row in r.rows:
            detail = re.sub(r"\s+", " ", row.detail).replace("|", "/")[:120]
            out.append(
                f"| {row.brief} | {row.case} | {row.defect or 'none'} | {row.outcome} | {detail} "
                f"| {row.loops} | {row.cost_usd:.4f} | {row.latency_ms / 1000:.1f} |"
            )
        verdict = "PASS" if r.passed else "FAIL: " + "; ".join(r.failures)
        out += ["", f"Gate: {verdict}", ""]
    return "\n".join(out)


def write_results(results: list[SuiteResult], out_dir: Path, stem: str) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    j, m = out_dir / f"{stem}.json", out_dir / f"{stem}.md"
    j.write_text(json.dumps([asdict(r) for r in results], indent=2) + "\n")
    m.write_text(to_markdown(results))
    return j, m
