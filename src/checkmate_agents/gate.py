"""The human gate: approve, send back with a note, or stop.

An approval records the content hash of every artifact in the packet plus the
ledger head at that moment. The same record is written next to the packet
(`approval.json`), outside the database, so rewriting the ledger is caught too.
Any later change to an approved file voids the approval and blocks release.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from checkmate_agents.engine import Workspace, rerun_task
from checkmate_agents.hashing import sha256_bytes
from checkmate_agents.state import run_state


class GateError(RuntimeError):
    pass


@dataclass
class ApprovalStatus:
    state: str  # none | valid | void
    changed: list[str] = field(default_factory=list)
    reason: str | None = None
    approval: dict | None = None


def _file_hash(path: Path) -> str | None:
    return sha256_bytes(path.read_bytes()) if path.exists() else None


def _last_packet(ws: Workspace, run_id: str) -> dict[str, str]:
    for e in reversed(ws.ledger.events(run_id)):
        if e.kind == "awaiting_review":
            return e.payload["packet"]
    raise GateError(f"{run_id} has no packet to review")


def _anchor_path(ws: Workspace, run_id: str) -> Path:
    return ws.runs / run_id / "approval.json"


def approve(ws: Workspace, run_id: str, approver: str) -> dict:
    state = run_state(ws.ledger, run_id)
    if state.status != "awaiting review":
        raise GateError(f"{run_id} is {state.status}; only a run awaiting review can be approved")
    packet = _last_packet(ws, run_id)
    folder = ws.packet_dir(run_id)
    edited = [name for name, digest in packet.items() if _file_hash(folder / name) != digest]
    if edited:
        raise GateError(
            "packet files differ from what the checker judged: "
            + ", ".join(edited)
            + ". Send the task back instead of approving an edited file."
        )
    head = ws.ledger.events()[-1]
    record = {
        "approver": approver,
        "artifacts": packet,
        "checker_passed": {n: t.checker_passed for n, t in state.tasks.items()},
        "ledger_head": {"seq": head.seq, "hash": head.hash},
    }
    event = ws.ledger.append(run_id, "approved", record)
    anchor = {**record, "approval_event": {"seq": event.seq, "hash": event.hash}, "ts": event.ts}
    _anchor_path(ws, run_id).write_text(json.dumps(anchor, indent=2) + "\n")
    return anchor


def approval_status(ws: Workspace, run_id: str, *, record_void: bool = True) -> ApprovalStatus:
    state = run_state(ws.ledger, run_id)
    approval = state.approval
    if approval is None:
        return ApprovalStatus("none")
    folder = ws.packet_dir(run_id)
    if "voided" in approval:
        # A void is final: putting the old bytes back does not restore the approval.
        v = approval["voided"]
        return ApprovalStatus("void", list(v.get("changed", {})), v["reason"], approval)
    changed = [
        name
        for name, digest in approval["artifacts"].items()
        if _file_hash(folder / name) != digest
    ]
    reason = None
    if changed:
        reason = "approved file changed after approval: " + ", ".join(changed)
    else:
        anchor_file = _anchor_path(ws, run_id)
        anchor = json.loads(anchor_file.read_text()) if anchor_file.exists() else None
        by_seq = {e.seq: e for e in ws.ledger.events()}
        ev = by_seq.get(approval["seq"])
        if anchor is None:
            reason = "approval record next to the packet is missing"
        elif ev is None or ev.hash != anchor["approval_event"]["hash"]:
            reason = "ledger no longer matches the approval record"
    if reason is None:
        return ApprovalStatus("valid", approval=approval)
    if record_void:
        ws.ledger.append(
            run_id,
            "approval_voided",
            {
                "approval_seq": approval["seq"],
                "reason": reason,
                "changed": {n: _file_hash(folder / n) for n in changed},
            },
        )
    return ApprovalStatus("void", changed, reason, approval)


def release(ws: Workspace, run_id: str) -> dict:
    status = approval_status(ws, run_id)
    if status.state != "valid":
        raise GateError(
            f"release blocked: approval is {status.state.upper()}. {status.reason or ''}"
        )
    check = ws.ledger.verify()
    if not check.ok:
        raise GateError(f"release blocked: ledger fails verify at event {check.bad_seq}")
    assert status.approval is not None
    record = {"artifacts": status.approval["artifacts"]}
    ws.ledger.append(run_id, "released", record)
    return record


def send_back(
    ws: Workspace, run_id: str, task: str, note: str, approver: str, on_event=None, roster=None
):
    state = run_state(ws.ledger, run_id)
    if state.mode != "replay" and (roster is None or roster.mode != state.mode):
        # Checked before anything is written, so a refused send-back leaves no trace.
        raise GateError(
            f"{run_id} ran on {state.mode} models; send it back with --live and a spend cap"
        )
    if state.status not in ("awaiting review", "approved", "approval void", "escalated"):
        raise GateError(f"{run_id} is {state.status}; nothing to send back")
    if task not in state.tasks:
        raise GateError(f"{run_id} has no task named {task}")
    ws.ledger.append(run_id, "sent_back_by_person", {"by": approver, "note": note}, task=task)
    return rerun_task(ws, run_id, task, note, on_event=on_event, roster=roster)


def stop(ws: Workspace, run_id: str, approver: str, reason: str = "") -> None:
    state = run_state(ws.ledger, run_id)
    if state.status in ("stopped", "released"):
        raise GateError(f"{run_id} is already {state.status}")
    ws.ledger.append(run_id, "stopped", {"by": approver, "reason": reason})
