"""Which model answers for each family in a run.

A roster is built once, from a charter and a mode, and travels with the run: the mode is
recorded at ``run_started`` so a send-back can insist on the same kind of models. This is
the one place that knows how families map to adapters (recorded replies or live HTTPS).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from checkmate_agents.charter import Charter
from checkmate_agents.models import Model, ReplayModel

REPLAY, LIVE = "replay", "live"


@dataclass(frozen=True)
class Roster:
    mode: str
    models: Mapping[str, Model]
    meter: object | None = field(default=None, compare=False)  # SpendMeter when live

    def __post_init__(self):
        if self.mode not in (REPLAY, LIVE):
            raise ValueError(f"unknown model mode {self.mode!r}")
        if not self.models:
            raise ValueError("a roster needs at least one model")

    def model(self, family: str) -> Model:
        try:
            return self.models[family]
        except KeyError:
            raise KeyError(f"no model for family {family!r} in this roster") from None

    def answered_by(self, family: str) -> Roster:
        """Every family answered by one family's model: the same-family checker ablation."""
        one = self.model(family)
        return Roster(self.mode, {f: one for f in self.models}, self.meter)


def charter_families(charter: Charter) -> set[str]:
    """Every model family the charter's supervisor, owners and checkers use."""
    families = {charter.supervisor.model.family}
    for r in charter.roles:
        families |= {r.owner.model.family, r.checker.model.family}
    return families


def replay(replies: Path, families: set[str]) -> Roster:
    return Roster(REPLAY, {f: ReplayModel(replies, family=f) for f in sorted(families)})


def live(families: set[str], spend_cap: float, environ=None) -> Roster:
    """Fails before any call if a family is not configured."""
    from checkmate_agents.live import SpendMeter, live_models

    meter = SpendMeter(spend_cap)
    return Roster(LIVE, live_models(families, meter, environ), meter)
