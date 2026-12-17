"""Model interface, plus a replay model that serves recorded replies.

The replay model is what lets the demo and CI run without API keys: every reply
an agent receives is read from a JSON fixture keyed by agent and attempt. Real
vendor adapters will implement the same `Model` protocol.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class ModelRequest:
    agent: str
    task: str
    attempt: int
    system: str
    prompt: str


@dataclass(frozen=True)
class ModelReply:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0


class Model(Protocol):
    family: str
    name: str

    def complete(self, request: ModelRequest) -> ModelReply: ...


class ReplayMissing(LookupError):
    pass


@dataclass
class ReplayModel:
    """Serves `<fixtures>/<agent>/attempt-<n>.json` for each request."""

    fixtures: Path
    family: str
    name: str = "replay"
    calls: list[ModelRequest] = field(default_factory=list)

    def complete(self, request: ModelRequest) -> ModelReply:
        path = Path(self.fixtures) / request.agent / f"attempt-{request.attempt}.json"
        if not path.exists():
            raise ReplayMissing(f"no recorded reply at {path}")
        data = json.loads(path.read_text())
        self.calls.append(request)
        usage = data.get("usage", {})
        text = data["reply"]
        if not isinstance(text, str):
            text = json.dumps(text, indent=2, sort_keys=True)
        return ModelReply(
            text=text,
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            cost_usd=float(usage.get("cost_usd", 0.0)),
            latency_ms=int(usage.get("latency_ms", 0)),
        )
