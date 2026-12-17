import json
import shutil
from pathlib import Path

import pytest

from checkmate_agents.engine import Workspace

ROOT = Path(__file__).parent.parent
DEMO = ROOT / "examples" / "fernhill-onboarding"


def _reply(path: Path) -> dict:
    return json.loads(path.read_text())


@pytest.fixture
def ws(tmp_path):
    workspace = Workspace(tmp_path / "ws")
    yield workspace
    workspace.close()


@pytest.fixture
def make_scenario(tmp_path):
    """Copy the demo scenario and let a test replace replies: {agent: [reply, ...]}."""
    counter = {"n": 0}

    def build(replies: dict[str, list[dict]] | None = None, brief_extra: str = "") -> Path:
        counter["n"] += 1
        dest = tmp_path / f"scenario-{counter['n']}"
        shutil.copytree(DEMO, dest)
        shutil.copy(ROOT / "examples" / "org.yaml", tmp_path / "org.yaml")
        if brief_extra:
            brief = dest / "brief.md"
            brief.write_text(brief.read_text() + "\n" + brief_extra + "\n")
        for agent, items in (replies or {}).items():
            agent_dir = dest / "replies" / agent
            shutil.rmtree(agent_dir, ignore_errors=True)
            agent_dir.mkdir(parents=True)
            for i, item in enumerate(items, start=1):
                if item is not None:
                    (agent_dir / f"attempt-{i}.json").write_text(json.dumps(item))
        return dest

    return build


@pytest.fixture
def demo_replies():
    owner = DEMO / "replies" / "scope-owner"
    checker = DEMO / "replies" / "scope-checker"
    return {
        "bad": _reply(owner / "attempt-1.json"),
        "good": _reply(owner / "attempt-2.json"),
        "pass": _reply(checker / "attempt-2.json"),
    }
