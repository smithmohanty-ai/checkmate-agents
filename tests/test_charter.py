import copy
from pathlib import Path

import pytest

from checkmate_agents.charter import CharterError, load_charter, parse_charter

EXAMPLE = Path(__file__).parent.parent / "examples" / "org.yaml"


def base() -> dict:
    import yaml

    return yaml.safe_load(EXAMPLE.read_text())


def test_example_charter_loads():
    charter = load_charter(EXAMPLE)
    assert charter.supervisor.agent == "supervisor"
    assert [r.name for r in charter.roles] == ["scope", "criteria", "risks"]
    for role in charter.roles:
        assert role.owner.agent and role.checker.agent
        assert role.token_budget > 0
        assert role.rework_limit == 2
    families = {r.owner.model.family for r in charter.roles} | {
        r.checker.model.family for r in charter.roles
    }
    assert families == {"family-a", "family-b"}


def test_same_family_checker_rejected_with_role_name():
    data = base()
    data["roles"][0]["checker"]["model"]["family"] = "family-a"
    with pytest.raises(CharterError) as exc:
        parse_charter(data)
    assert "scope" in str(exc.value)
    assert "same as owner" in str(exc.value)


def test_same_family_allowed_with_override():
    data = base()
    data["roles"][0]["checker"]["model"]["family"] = "family-a"
    data["roles"][0]["allow_same_family"] = True
    assert parse_charter(data).role("scope").allow_same_family


def test_rework_limit_above_two_rejected():
    data = base()
    data["roles"][1]["rework_limit"] = 3
    with pytest.raises(CharterError, match="rework_limit"):
        parse_charter(data)


def test_owner_cannot_be_its_own_checker():
    data = base()
    data["roles"][0]["checker"]["agent"] = "scope-owner"
    with pytest.raises(CharterError, match="different agents"):
        parse_charter(data)


def test_unknown_dependency_rejected():
    data = copy.deepcopy(base())
    data["roles"][2]["depends_on"] = ["pricing"]
    with pytest.raises(CharterError, match="unknown dependency"):
        parse_charter(data)


@pytest.mark.parametrize("name", ["../escape.json", "sub/scope.json", "/abs.json", ".."])
def test_artifact_must_be_a_bare_file_name(name):
    data = base()
    data["roles"][0]["artifact"] = name
    with pytest.raises(CharterError, match="artifact"):
        parse_charter(data)


def test_unknown_field_rejected():
    data = base()
    data["roles"][0]["checker"]["can_write"] = True
    with pytest.raises(CharterError):
        parse_charter(data)
