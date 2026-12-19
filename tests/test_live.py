"""The live adapter, tested with a fake transport: nothing here calls out."""

import json

import pytest

from checkmate_agents.live import (
    ChatModel,
    FamilyConfig,
    LiveConfigError,
    ModelCallError,
    SpendCapReached,
    SpendMeter,
    live_models,
)
from checkmate_agents.models import ModelRequest

ENV = {
    "CHECKMATE_FAMILY_A_BASE_URL": "https://models.example.test/v1/",
    "CHECKMATE_FAMILY_A_MODEL": "small-model",
    "CHECKMATE_FAMILY_A_API_KEY": "test-key-not-real",
    "CHECKMATE_FAMILY_A_PRICE_IN": "3",
    "CHECKMATE_FAMILY_A_PRICE_OUT": "15",
}


def request():
    return ModelRequest(agent="scope-owner", task="scope", attempt=1, system="s", prompt="p")


def fake(reply_text="{}", t_in=1000, t_out=200, seen=None):
    def transport(url, headers, body, timeout):
        if seen is not None:
            seen.append((url, headers, json.loads(body)))
        return {
            "choices": [{"message": {"content": reply_text}}],
            "usage": {"prompt_tokens": t_in, "completion_tokens": t_out},
        }

    return transport


def model(cap=1.0, **kw):
    cfg = FamilyConfig.from_env("family-a", ENV)
    return ChatModel(cfg, SpendMeter(cap), transport=fake(**kw))


def test_config_reads_env_and_strips_slash():
    cfg = FamilyConfig.from_env("family-a", ENV)
    assert cfg.base_url == "https://models.example.test/v1"
    assert (cfg.model, cfg.price_in, cfg.price_out) == ("small-model", 3.0, 15.0)
    assert "test-key-not-real" not in repr(cfg)


def test_missing_family_names_every_missing_variable():
    with pytest.raises(LiveConfigError) as exc:
        FamilyConfig.from_env("family-b", ENV)
    msg = str(exc.value)
    for name in ("BASE_URL", "MODEL", "API_KEY"):
        assert f"CHECKMATE_FAMILY_B_{name}" in msg


def test_plain_http_is_refused():
    env = {**ENV, "CHECKMATE_FAMILY_A_BASE_URL": "http://models.example.test/v1"}
    with pytest.raises(LiveConfigError, match="https"):
        FamilyConfig.from_env("family-a", env)


def test_bad_price_is_refused():
    with pytest.raises(LiveConfigError, match="numbers"):
        FamilyConfig.from_env("family-a", {**ENV, "CHECKMATE_FAMILY_A_PRICE_IN": "cheap"})


def test_live_models_fails_before_any_call_if_one_family_is_missing():
    with pytest.raises(LiveConfigError):
        live_models({"family-a", "family-b"}, SpendMeter(1.0), ENV)


def test_call_logs_tokens_cost_and_sends_the_request():
    seen = []
    cfg = FamilyConfig.from_env("family-a", ENV)
    m = ChatModel(cfg, SpendMeter(1.0), transport=fake('{"ok": 1}', seen=seen))
    reply = m.complete(request())
    assert reply.text == '{"ok": 1}'
    assert (reply.input_tokens, reply.output_tokens) == (1000, 200)
    assert reply.cost_usd == pytest.approx((1000 * 3 + 200 * 15) / 1e6)
    url, headers, body = seen[0]
    assert url == "https://models.example.test/v1/chat/completions"
    assert body["model"] == "small-model" and body["temperature"] == 0
    assert [x["role"] for x in body["messages"]] == ["system", "user"]
    assert headers["Authorization"].startswith("Bearer ")
    call = m.meter.calls[0]
    assert (call.agent, call.task, call.attempt) == ("scope-owner", "scope", 1)


def test_spend_cap_stops_the_next_call():
    m = model(cap=0.005)  # one call costs $0.006
    m.complete(request())
    with pytest.raises(SpendCapReached):
        m.complete(request())
    assert len(m.meter.calls) == 1


def test_reply_without_content_is_an_error_not_a_pass():
    cfg = FamilyConfig.from_env("family-a", ENV)
    m = ChatModel(cfg, SpendMeter(1.0), transport=lambda *a: {"choices": []})
    with pytest.raises(ModelCallError):
        m.complete(request())


def test_owner_model_failure_escalates_the_task(ws, make_scenario):
    from checkmate_agents.engine import start_run
    from checkmate_agents.models import ReplayModel

    scenario = make_scenario()

    class Down:
        family, name = "family-a", "down"

        def complete(self, request):
            raise ModelCallError("HTTP 503 Service Unavailable")

    models = {
        "family-a": Down(),
        "family-b": ReplayModel(scenario / "replies", family="family-b"),
    }
    from checkmate_agents.roster import LIVE, Roster

    run_id = start_run(ws, scenario, roster=Roster(LIVE, models))
    esc = [e for e in ws.ledger.events(run_id) if e.kind == "task_escalated"]
    assert esc and "owner model unavailable" in esc[0].payload["reason"]
    assert "test-key" not in esc[0].payload["reason"]


def test_roster_live_records_mode_and_same_family_swaps_every_family():
    from checkmate_agents.roster import LIVE, Roster, live

    env = ENV | {k.replace("_A_", "_B_"): v for k, v in ENV.items()}
    r = live({"family-a", "family-b"}, 1.0, env)
    assert r.mode == LIVE and r.meter is not None and set(r.models) == {"family-a", "family-b"}
    same = r.answered_by("family-a")
    assert same.model("family-b") is r.model("family-a") and same.mode == LIVE
    with pytest.raises(ValueError):
        Roster("cloud", r.models)
