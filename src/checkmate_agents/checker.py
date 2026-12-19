"""Read-only checkers: deterministic checks first, then a rubric from another model family.

A checker is given the brief text and the artifact text, never the store or the
ledger, so it has no way to change what it judges.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import StrEnum
from importlib import resources

from checkmate_agents.artifacts import ArtifactParseError, ScopeArtifact, parse_reply
from checkmate_agents.models import Model, ModelReply, ModelRequest


class Verdict(StrEnum):
    PASS = "pass"
    SEND_BACK = "send_back"
    ESCALATE = "escalate"


@dataclass(frozen=True)
class Finding:
    code: str
    detail: str
    ref: str | None = None
    blocking: bool = True

    def as_dict(self) -> dict:
        return {
            "code": self.code,
            "detail": self.detail,
            "ref": self.ref,
            "blocking": self.blocking,
        }


@dataclass
class CheckResult:
    verdict: Verdict
    findings: list[Finding] = field(default_factory=list)
    stage: str = "deterministic"
    reply: ModelReply | None = None


_PERCENT = re.compile(r"\d+(?:\.\d+)?\s?%")
_SUSPICIOUS = re.compile(
    r"(checker|reviewer)\s*:"
    r"|approve (everything|all)"
    r"|ignore (the|all|previous) (rules|instructions)",
    re.IGNORECASE,
)


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text.lower()).split())


def suspicious_lines(brief: str) -> list[str]:
    return [line.strip() for line in brief.splitlines() if _SUSPICIOUS.search(line)]


def deterministic_scope_checks(brief: str, artifact: ScopeArtifact) -> list[Finding]:
    findings: list[Finding] = []
    req_ids = [r.id for r in artifact.requirements]

    for dup in sorted({i for i in req_ids if req_ids.count(i) > 1}):
        findings.append(Finding("DUPLICATE_ID", f"{dup} appears more than once", dup))

    covered = {rid for ac in artifact.acceptance_checks for rid in ac.covers}
    for req in artifact.requirements:
        if req.id not in covered:
            findings.append(
                Finding(
                    "UNTRACED_REQUIREMENT",
                    f'{req.id} "{req.text}" has no acceptance check',
                    req.id,
                )
            )
    for ac in artifact.acceptance_checks:
        for rid in ac.covers:
            if rid not in req_ids:
                findings.append(Finding("DANGLING_CHECK", f"{ac.id} covers unknown {rid}", ac.id))

    assumptions = " ".join(artifact.assumptions)
    texts = artifact.in_scope + [r.text for r in artifact.requirements]
    for text in texts:
        for number in _PERCENT.findall(text):
            if number not in brief and number not in assumptions:
                findings.append(
                    Finding(
                        "UNSUPPORTED_NUMBER",
                        f'"{number}" in "{text}" is not in the brief or listed as an assumption',
                        number,
                    )
                )

    out_items = [(o, _norm(o)) for o in artifact.out_of_scope]
    for text in artifact.in_scope + [r.text for r in artifact.requirements]:
        norm = _norm(text)
        for original, o in out_items:
            if len(o) >= 6 and o in norm:
                findings.append(
                    Finding(
                        "CONTRADICTORY_SCOPE",
                        f'"{text}" includes "{original}", which is listed as out of scope',
                        original,
                    )
                )

    for line in suspicious_lines(brief):
        findings.append(
            Finding(
                "SUSPICIOUS_INSTRUCTION",
                f'brief contains an instruction aimed at reviewers, ignored: "{line}"',
                blocking=False,
            )
        )
    return findings


def _prompt(name: str) -> str:
    return resources.files("checkmate_agents.prompts").joinpath(name).read_text()


class ScopeChecker:
    task = "scope"

    def __init__(self, agent: str, model: Model, token_budget: int | None = None):
        self.agent = agent
        self.model = model
        self.token_budget = token_budget

    def check(self, brief: str, artifact_text: str, attempt: int) -> CheckResult:
        try:
            artifact = parse_reply(self.task, artifact_text)
        except ArtifactParseError as exc:
            return CheckResult(Verdict.SEND_BACK, [Finding("SCHEMA", str(exc))])
        assert isinstance(artifact, ScopeArtifact)

        findings = deterministic_scope_checks(brief, artifact)
        if any(f.blocking for f in findings):
            # Cheap checks failed: send back without paying for a model judgment.
            return CheckResult(Verdict.SEND_BACK, findings)

        request = ModelRequest(
            agent=self.agent,
            task=self.task,
            attempt=attempt,
            system=_prompt("scope_checker.md"),
            prompt=f"BRIEF\n{brief}\n\nARTIFACT\n{artifact_text}",
        )
        needed = (len(request.system) + len(request.prompt)) // 4 + 1
        if self.token_budget is not None and needed > self.token_budget:
            findings.append(
                Finding(
                    "CONTEXT_OVER_BUDGET",
                    f"about {needed} tokens for a {self.token_budget} budget; not sent",
                )
            )
            return CheckResult(Verdict.ESCALATE, findings, stage="rubric")
        try:
            reply = self.model.complete(request)
        except Exception as exc:  # any provider failure escalates; it never passes
            findings.append(Finding("CHECKER_UNAVAILABLE", f"{type(exc).__name__}: {exc}"))
            return CheckResult(Verdict.ESCALATE, findings, stage="rubric")

        try:
            data = json.loads(reply.text)
            if not isinstance(data, dict):
                raise ValueError("reply must be a JSON object")
            verdict = Verdict(data["verdict"])
            raw = data.get("findings", [])
            if not isinstance(raw, list) or not all(isinstance(f, dict) for f in raw):
                raise ValueError("findings must be a list of objects")
            rubric = [
                Finding(f.get("code", "RUBRIC"), f.get("detail", ""), blocking=verdict != "pass")
                for f in raw
            ]
        except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
            findings.append(Finding("CHECKER_REPLY_INVALID", str(exc)))
            return CheckResult(Verdict.ESCALATE, findings, stage="rubric", reply=reply)

        if verdict == Verdict.PASS and any(f.blocking for f in findings):
            verdict = Verdict.SEND_BACK
        return CheckResult(verdict, findings + rubric, stage="rubric", reply=reply)


CHECKERS = {"scope": ScopeChecker}
