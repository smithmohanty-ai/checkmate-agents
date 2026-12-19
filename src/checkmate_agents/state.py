"""Fold a run's ledger events into its current state."""

from __future__ import annotations

from dataclasses import dataclass, field

from checkmate_agents.ledger import Ledger


@dataclass
class TaskState:
    status: str = "assigned"
    attempts: int = 0
    artifact: str | None = None
    checker_passed: bool = False
    last_findings: list[dict] = field(default_factory=list)


@dataclass
class RunState:
    run_id: str
    status: str = "unknown"
    scenario: str = ""
    mode: str = "replay"
    charter_path: str = ""
    tasks: dict[str, TaskState] = field(default_factory=dict)
    approval: dict | None = None
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0
    events: int = 0


def run_state(ledger: Ledger, run_id: str) -> RunState:
    events = ledger.events(run_id)
    if not events:
        raise KeyError(f"no run named {run_id}")
    st = RunState(run_id=run_id, events=len(events))
    for e in events:
        p = e.payload
        if "input_tokens" in p:
            st.model_calls += 1
            st.input_tokens += p["input_tokens"]
            st.output_tokens += p["output_tokens"]
            st.cost_usd += p["cost_usd"]
            st.latency_ms += p["latency_ms"]
        if e.kind == "run_started":
            st.status = "running"
            st.scenario = p["scenario"]
            st.charter_path = p["charter"]
            st.mode = p.get("models", "replay")
            for name in p["tasks"]:
                st.tasks[name] = TaskState()
        elif e.kind == "owner_submitted":
            t = st.tasks[e.task]
            t.status = "checking"
            t.attempts = e.attempt
            t.artifact = p["artifact"]
            t.checker_passed = False
        elif e.kind == "checker_verdict":
            st.tasks[e.task].last_findings = p["findings"]
        elif e.kind == "task_sent_back":
            st.tasks[e.task].status = "sent back"
        elif e.kind == "task_passed":
            st.tasks[e.task].status = "passed"
            st.tasks[e.task].checker_passed = True
        elif e.kind == "task_escalated":
            st.tasks[e.task].status = "escalated"
        elif e.kind == "awaiting_review":
            st.status = "awaiting review"
            st.approval = None
        elif e.kind == "approved":
            st.status = "approved"
            st.approval = {**p, "seq": e.seq, "ts": e.ts}
        elif e.kind == "approval_voided":
            st.status = "approval void"
            if st.approval is not None:
                st.approval = {**st.approval, "voided": p}
        elif e.kind == "sent_back_by_person":
            st.status = "running"
            st.approval = None
        elif e.kind == "stopped":
            st.status = "stopped"
            st.approval = None
        elif e.kind == "released":
            st.status = "released"
    return st
