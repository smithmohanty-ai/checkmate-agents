"""Live model adapter, configured per model family from the environment.

One adapter speaks the widely used chat-completions request shape over HTTPS
(`POST <base>/chat/completions` with `model` and `messages`, reply in
`choices[0].message.content`, token counts in `usage`). Most hosted model vendors
offer an endpoint in that shape, so two families from two vendors need no extra
code: only two sets of environment variables.

    CHECKMATE_FAMILY_A_BASE_URL   https://... (no trailing /chat/completions)
    CHECKMATE_FAMILY_A_MODEL      model id at that endpoint
    CHECKMATE_FAMILY_A_API_KEY    read from the environment only; never logged or stored
    CHECKMATE_FAMILY_A_PRICE_IN   USD per million input tokens (for the cost log)
    CHECKMATE_FAMILY_A_PRICE_OUT  USD per million output tokens

and the same with FAMILY_B. The family names come from the charter
(`family-a` becomes `FAMILY_A`).

Every call goes through a `SpendMeter`, which refuses a call once the run's spend
reaches its cap, and records tokens, cost and latency per call.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field

from checkmate_agents.models import ModelReply, ModelRequest

PREFIX = "CHECKMATE_"


class LiveConfigError(RuntimeError):
    pass


class SpendCapReached(RuntimeError):
    pass


class ModelCallError(RuntimeError):
    pass


def env_key(family: str) -> str:
    return PREFIX + family.upper().replace("-", "_")


@dataclass(frozen=True)
class FamilyConfig:
    family: str
    base_url: str
    model: str
    api_key: str = field(repr=False)
    price_in: float  # USD per million input tokens
    price_out: float

    @classmethod
    def from_env(cls, family: str, environ: dict[str, str] | None = None) -> FamilyConfig:
        env = os.environ if environ is None else environ
        k = env_key(family)
        missing = [
            f"{k}_{name}" for name in ("BASE_URL", "MODEL", "API_KEY") if not env.get(f"{k}_{name}")
        ]
        if missing:
            raise LiveConfigError(f"family '{family}' is not configured: set {', '.join(missing)}")
        base = env[f"{k}_BASE_URL"].rstrip("/")
        if not base.startswith("https://"):
            raise LiveConfigError(f"{k}_BASE_URL must start with https://")
        try:
            price_in = float(env.get(f"{k}_PRICE_IN", "0"))
            price_out = float(env.get(f"{k}_PRICE_OUT", "0"))
        except ValueError as exc:
            raise LiveConfigError(f"{k}_PRICE_IN and _PRICE_OUT must be numbers") from exc
        return cls(family, base, env[f"{k}_MODEL"], env[f"{k}_API_KEY"], price_in, price_out)


@dataclass
class CallRecord:
    family: str
    model: str
    agent: str
    task: str
    attempt: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_ms: int


@dataclass
class SpendMeter:
    """Shared by every model in a run: one cap, one call log."""

    cap_usd: float
    spent_usd: float = 0.0
    calls: list[CallRecord] = field(default_factory=list)

    def before_call(self) -> None:
        if self.spent_usd >= self.cap_usd:
            raise SpendCapReached(
                f"spend cap ${self.cap_usd:.2f} reached (${self.spent_usd:.4f} spent); "
                "no further model calls in this run"
            )

    def record(self, rec: CallRecord) -> None:
        self.calls.append(rec)
        self.spent_usd += rec.cost_usd


Transport = Callable[[str, dict[str, str], bytes, float], dict]


def _http_post(url: str, headers: dict[str, str], body: bytes, timeout: float) -> dict:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310  https only
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        # The status and reason only: the body can echo the request.
        raise ModelCallError(f"HTTP {exc.code} {exc.reason}") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ModelCallError(f"request failed: {exc}") from None


@dataclass
class ChatModel:
    """A live model behind a chat-completions endpoint."""

    config: FamilyConfig
    meter: SpendMeter
    timeout_s: float = 120.0
    max_output_tokens: int = 2000
    transport: Transport = _http_post  # replaced in tests, which never call out

    @property
    def family(self) -> str:
        return self.config.family

    @property
    def name(self) -> str:
        return self.config.model

    def complete(self, request: ModelRequest) -> ModelReply:
        self.meter.before_call()
        body = json.dumps(
            {
                "model": self.config.model,
                "max_tokens": self.max_output_tokens,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": request.system},
                    {"role": "user", "content": request.prompt},
                ],
            }
        ).encode()
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.config.api_key}",
        }
        t0 = time.monotonic()
        data = self.transport(
            f"{self.config.base_url}/chat/completions", headers, body, self.timeout_s
        )
        latency_ms = int((time.monotonic() - t0) * 1000)
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelCallError("reply has no choices[0].message.content") from exc
        if not isinstance(text, str):
            raise ModelCallError("reply content is not text")
        usage = data.get("usage") or {}
        t_in = int(usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0)
        t_out = int(usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0)
        cost = (t_in * self.config.price_in + t_out * self.config.price_out) / 1_000_000
        self.meter.record(
            CallRecord(
                self.family,
                self.name,
                request.agent,
                request.task,
                request.attempt,
                t_in,
                t_out,
                round(cost, 6),
                latency_ms,
            )
        )
        return ModelReply(text, t_in, t_out, round(cost, 6), latency_ms)


def live_models(families: set[str], meter: SpendMeter, environ=None) -> dict[str, ChatModel]:
    """One live model per charter family. Fails before any call if one is not configured."""
    configs = [FamilyConfig.from_env(f, environ) for f in sorted(families)]
    return {c.family: ChatModel(c, meter) for c in configs}
