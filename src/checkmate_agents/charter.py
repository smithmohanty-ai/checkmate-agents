"""The charter (org.yaml): who owns each artifact, who checks it, and the limits."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

MAX_REWORK_LIMIT = 2


class CharterError(ValueError):
    """Raised when a charter cannot be loaded. The message names the role and reason."""


class ModelRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    family: str = Field(min_length=1, description="Model family, e.g. family-a")
    name: str = Field(min_length=1, description="Model name within the family")


class AgentRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent: str = Field(min_length=1)
    model: ModelRef


class Role(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    artifact: str = Field(
        pattern=r"^[A-Za-z0-9_-][A-Za-z0-9._-]*$",
        description="Bare file name of the artifact this role owns (no folders)",
    )
    depends_on: list[str] = Field(default_factory=list)
    owner: AgentRef
    checker: AgentRef
    tools: list[str] = Field(default_factory=list)
    token_budget: int = Field(gt=0)
    rework_limit: int = Field(ge=0, le=MAX_REWORK_LIMIT)
    allow_same_family: bool = False

    @model_validator(mode="after")
    def _checker_independent(self) -> Role:
        if self.owner.agent == self.checker.agent:
            raise ValueError(f"role '{self.name}': owner and checker must be different agents")
        same = self.owner.model.family == self.checker.model.family
        if same and not self.allow_same_family:
            raise ValueError(
                f"role '{self.name}': checker '{self.checker.agent}' uses model family "
                f"'{self.checker.model.family}', the same as owner '{self.owner.agent}'. "
                "Use another family or set allow_same_family: true."
            )
        return self


class Charter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    org: str = Field(min_length=1)
    supervisor: AgentRef
    roles: list[Role] = Field(min_length=1)

    @model_validator(mode="after")
    def _roles_consistent(self) -> Charter:
        names = [r.name for r in self.roles]
        dupes = sorted({n for n in names if names.count(n) > 1})
        if dupes:
            raise ValueError(f"duplicate role names: {', '.join(dupes)}")
        artifacts = [r.artifact for r in self.roles]
        if len(set(artifacts)) != len(artifacts):
            raise ValueError("each role must own a distinct artifact")
        for role in self.roles:
            missing = [d for d in role.depends_on if d not in names]
            if missing:
                raise ValueError(f"role '{role.name}': unknown dependency {missing}")
        return self

    def role(self, name: str) -> Role:
        for r in self.roles:
            if r.name == name:
                return r
        raise KeyError(name)


def _first_error(exc: ValidationError) -> str:
    err = exc.errors()[0]
    loc = ".".join(str(p) for p in err["loc"])
    msg = err["msg"].removeprefix("Value error, ")
    return f"{loc}: {msg}" if loc else msg


def parse_charter(data: dict) -> Charter:
    try:
        return Charter.model_validate(data)
    except ValidationError as exc:
        raise CharterError(f"invalid charter: {_first_error(exc)}") from exc


def load_charter(path: str | Path) -> Charter:
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text())
    except (OSError, yaml.YAMLError) as exc:
        raise CharterError(f"cannot read charter {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise CharterError(f"charter {path} must be a mapping")
    return parse_charter(data)
