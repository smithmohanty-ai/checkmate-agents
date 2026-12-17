"""Artifact schemas. Phase 1 ships the scope artifact; criteria and risks follow."""

from __future__ import annotations

import json

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Requirement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^REQ-\d{2}$")
    text: str = Field(min_length=1)


class AcceptanceCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^AC-\d{2}$")
    covers: list[str] = Field(min_length=1)
    check: str = Field(min_length=1)


class UncertaintyFlag(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim: str
    reason: str


class ScopeArtifact(BaseModel):
    """What is in and out, each requirement, and the check that proves it."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    in_scope: list[str] = Field(min_length=1)
    out_of_scope: list[str] = Field(default_factory=list)
    requirements: list[Requirement] = Field(min_length=1)
    acceptance_checks: list[AcceptanceCheck] = Field(min_length=1)
    assumptions: list[str] = Field(default_factory=list)
    uncertainty_flags: list[UncertaintyFlag] = Field(default_factory=list)


SCHEMAS: dict[str, type[BaseModel]] = {"scope": ScopeArtifact}


class ArtifactParseError(ValueError):
    pass


def parse_reply(task: str, text: str) -> BaseModel:
    """Parse an owner's reply into the task's schema. Tolerates a fenced code block."""
    body = text.strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[1].rsplit("```", 1)[0]
    try:
        return SCHEMAS[task].model_validate(json.loads(body))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise ArtifactParseError(str(exc).splitlines()[0]) from exc


def render(artifact: BaseModel) -> str:
    """The exact bytes stored, exported and approved: stable, readable JSON."""
    return json.dumps(artifact.model_dump(), indent=2, ensure_ascii=False) + "\n"
