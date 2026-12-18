"""Supervisor, owners and the owner/checker rework loop.

The supervisor plans tasks from the charter and assigns them; it never writes an
artifact. Each owner writes one artifact; its checker judges it. A send-back
returns the findings to the owner, at most `rework_limit` times, then the task
escalates to the person. Every step is an event in the ledger.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

import yaml

from checkmate_agents.artifacts import ArtifactParseError, parse_reply, render
from checkmate_agents.brand import STATE_DIR
from checkmate_agents.charter import Charter, Role, load_charter
from checkmate_agents.checker import CHECKERS, Verdict
from checkmate_agents.hashing import sha256_text
from checkmate_agents.ledger import Ledger
from checkmate_agents.models import Model, ModelRequest, ReplayModel
from checkmate_agents.store import ArtifactStore


class RunError(RuntimeError):
    pass


@dataclass(frozen=True)
class Scenario:
    root: Path
    brief_path: Path
    charter_path: Path
    replies: Path
    tasks: list[str]

    @property
    def brief(self) -> str:
        return self.brief_path.read_text()

    def charter(self) -> Charter:
        return load_charter(self.charter_path)


def load_scenario(path: str | Path) -> Scenario:
    root = Path(path).resolve()
    spec = yaml.safe_load((root / "scenario.yaml").read_text())
    return Scenario(
        root=root,
        brief_path=(root / spec.get("brief", "brief.md")).resolve(),
        charter_path=(root / spec.get("charter", "org.yaml")).resolve(),
        replies=(root / spec.get("replies", "replies")).resolve(),
        tasks=list(spec["tasks"]),
    )


class Workspace:
    """Local state: the ledger, the artifact store and exported packets."""

    def __init__(self, root: str | Path = "."):
        self.root = Path(root).resolve()
        self.state = self.root / STATE_DIR
        self.ledger = Ledger(self.state / "ledger.db")
        self.store = ArtifactStore(self.state / "artifacts")
        self.runs = self.root / "runs"

    def close(self) -> None:
        self.ledger.close()

    def packet_dir(self, run_id: str) -> Path:
        return self.runs / run_id / "packet"

    def new_run_id(self) -> str:
        return f"run-{len(self.ledger.runs()) + 1:04d}"


def _rel(path: Path) -> str:
    """Store paths relative to the working folder when possible, so logs stay portable."""
    try:
        return os.path.relpath(path)
    except ValueError:
        return str(path)


def plan(charter: Charter, only: list[str] | None = None) -> list[Role]:
    """Order roles so each comes after its dependencies (the supervisor's task graph)."""
    roles = [r for r in charter.roles if only is None or r.name in only]
    wanted = {r.name for r in roles}
    for r in roles:
        missing = [d for d in r.depends_on if d not in wanted]
        if missing:
            raise RunError(f"task '{r.name}' needs {missing}, which are not in this run")
    ordered: list[Role] = []
    done: set[str] = set()
    while roles:
        ready = [r for r in roles if set(r.depends_on) <= done]
        if not ready:
            raise RunError("task graph has a cycle")
        for r in ready:
            ordered.append(r)
            done.add(r.name)
            roles.remove(r)
    return ordered


def charter_families(charter: Charter) -> set[str]:
    """Every model family the charter's supervisor, owners and checkers use."""
    families = {charter.supervisor.model.family}
    for r in charter.roles:
        families |= {r.owner.model.family, r.checker.model.family}
    return families


def models_for(scenario: Scenario, charter: Charter) -> dict[str, Model]:
    return {f: ReplayModel(scenario.replies, family=f) for f in sorted(charter_families(charter))}


def _owner_prompt(task: str) -> str:
    return resources.files("checkmate_agents.prompts").joinpath(f"{task}_owner.md").read_text()


def _owner_message(brief: str, findings: list[dict], note: str | None) -> str:
    parts = [f"BRIEF\n{brief}"]
    if findings:
        lines = "\n".join(f"- [{f['code']}] {f['detail']}" for f in findings if f["blocking"])
        parts.append(f"YOUR LAST ATTEMPT WAS SENT BACK BY THE CHECKER\n{lines}")
    if note:
        parts.append(f"NOTE FROM THE PERSON REVIEWING\n{note}")
    return "\n\n".join(parts)


def estimate_tokens(*texts: str) -> int:
    """Rough count (4 characters a token) used to keep a call inside the role's budget."""
    return sum(len(t) for t in texts) // 4 + 1


def _usage(reply) -> dict:
    return {
        "input_tokens": reply.input_tokens,
        "output_tokens": reply.output_tokens,
        "cost_usd": reply.cost_usd,
        "latency_ms": reply.latency_ms,
    }


def run_task(
    ws: Workspace,
    run_id: str,
    scenario: Scenario,
    role: Role,
    models: dict[str, Model],
    *,
    first_attempt: int = 1,
    note: str | None = None,
    on_event=None,
) -> str:
    """Run one task through the owner/checker loop. Returns passed, or escalated."""
    log = ws.ledger
    emit = on_event or (lambda e: None)
    brief = scenario.brief
    owner_model = models[role.owner.model.family]
    checker = CHECKERS[role.name](
        role.checker.agent, models[role.checker.model.family], token_budget=role.token_budget
    )
    findings: list[dict] = []
    last_attempt = first_attempt + role.rework_limit

    for attempt in range(first_attempt, last_attempt + 1):
        request = ModelRequest(
            agent=role.owner.agent,
            task=role.name,
            attempt=attempt,
            system=_owner_prompt(role.name),
            prompt=_owner_message(brief, findings, note if attempt == first_attempt else None),
        )
        needed = estimate_tokens(request.system, request.prompt)
        failure = None
        if needed > role.token_budget:
            failure = f"context over budget: about {needed} tokens for a {role.token_budget} budget"
        else:
            try:
                reply = owner_model.complete(request)
            except Exception as exc:  # spend cap, outage, bad reply: never a silent pass
                failure = f"owner model unavailable: {type(exc).__name__}: {exc}"
        if failure:
            emit(
                log.append(
                    run_id,
                    "task_escalated",
                    {"artifact": None, "reason": failure},
                    task=role.name,
                    attempt=attempt,
                )
            )
            return "escalated"
        try:
            text = render(parse_reply(role.name, reply.text))
        except ArtifactParseError:
            text = reply.text  # stored as-is; the checker will send it back on schema
        digest = ws.store.put_text(text)
        emit(
            log.append(
                run_id,
                "owner_submitted",
                {"agent": role.owner.agent, "artifact": digest, **_usage(reply)},
                task=role.name,
                attempt=attempt,
            )
        )

        result = checker.check(brief, ws.store.get_text(digest), attempt)
        findings = [f.as_dict() for f in result.findings]
        usage = _usage(result.reply) if result.reply else {}
        emit(
            log.append(
                run_id,
                "checker_verdict",
                {
                    "agent": role.checker.agent,
                    "verdict": result.verdict.value,
                    "stage": result.stage,
                    "artifact": digest,
                    "findings": findings,
                    **usage,
                },
                task=role.name,
                attempt=attempt,
            )
        )

        if result.verdict == Verdict.PASS:
            emit(log.append(run_id, "task_passed", {"artifact": digest}, task=role.name))
            return "passed"
        if result.verdict == Verdict.ESCALATE or attempt == last_attempt:
            reason = (
                "checker escalated"
                if result.verdict == Verdict.ESCALATE
                else (f"still failing after {role.rework_limit} rework loops")
            )
            emit(
                log.append(
                    run_id,
                    "task_escalated",
                    {"artifact": digest, "reason": reason},
                    task=role.name,
                    attempt=attempt,
                )
            )
            return "escalated"
        emit(
            log.append(
                run_id,
                "task_sent_back",
                {"by": role.checker.agent, "rework_loop": attempt - first_attempt + 1},
                task=role.name,
                attempt=attempt,
            )
        )
    raise AssertionError("unreachable")


def export_packet(ws: Workspace, run_id: str) -> dict[str, str]:
    """Write the latest artifact of every task to runs/<run>/packet. Returns name -> hash."""
    from checkmate_agents.state import run_state  # local import: state reads the ledger

    state = run_state(ws.ledger, run_id)
    charter = load_charter(state.charter_path)
    out = ws.packet_dir(run_id)
    out.mkdir(parents=True, exist_ok=True)
    exported: dict[str, str] = {}
    for name, task in state.tasks.items():
        if task.artifact is None:
            continue
        filename = charter.role(name).artifact
        (out / filename).write_text(ws.store.get_text(task.artifact))
        exported[filename] = task.artifact
    return exported


def start_run(
    ws: Workspace,
    scenario_path: str | Path,
    on_event=None,
    models: dict[str, Model] | None = None,
    mode: str = "replay",
) -> str:
    """Start a run. ``mode`` is recorded so a later send-back reruns on the same kind of
    model: a live run is never quietly re-run on recorded replies."""
    if mode not in ("replay", "live"):
        raise RunError(f"unknown model mode {mode!r}")
    if mode == "live" and models is None:
        raise RunError("a live run needs its models")
    scenario = load_scenario(scenario_path)
    charter = scenario.charter()
    roles = plan(charter, scenario.tasks)
    run_id = ws.new_run_id()
    emit = on_event or (lambda e: None)
    emit(
        ws.ledger.append(
            run_id,
            "run_started",
            {
                "org": charter.org,
                "scenario": _rel(scenario.root),
                "charter": _rel(scenario.charter_path),
                "charter_hash": sha256_text(scenario.charter_path.read_text()),
                "brief": ws.store.put_text(scenario.brief),
                "tasks": [r.name for r in roles],
                "models": mode,
            },
        )
    )
    for role in roles:
        emit(
            ws.ledger.append(
                run_id,
                "task_assigned",
                {"owner": role.owner.agent, "checker": role.checker.agent},
                task=role.name,
            )
        )
    models = models or models_for(scenario, charter)
    for role in roles:
        run_task(ws, run_id, scenario, role, models, on_event=on_event)
    exported = export_packet(ws, run_id)
    emit(ws.ledger.append(run_id, "awaiting_review", {"packet": exported}))
    return run_id


def rerun_task(
    ws: Workspace,
    run_id: str,
    task: str,
    note: str,
    on_event=None,
    models: dict[str, Model] | None = None,
) -> str:
    """Person sent a task back with a note: the owner tries again with the note in context.
    A run started on live models must be given live models again."""
    from checkmate_agents.state import run_state

    state = run_state(ws.ledger, run_id)
    if models is None and state.mode == "live":
        raise RunError(f"{run_id} ran on live models; send it back with live models")
    scenario = load_scenario(state.scenario)
    charter = scenario.charter()
    role = charter.role(task)
    next_attempt = state.tasks[task].attempts + 1
    outcome = run_task(
        ws,
        run_id,
        scenario,
        role,
        models or models_for(scenario, charter),
        first_attempt=next_attempt,
        note=note,
        on_event=on_event,
    )
    exported = export_packet(ws, run_id)
    (on_event or (lambda e: None))(
        ws.ledger.append(run_id, "awaiting_review", {"packet": exported})
    )
    return outcome
