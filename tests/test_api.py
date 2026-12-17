import json
import threading
import urllib.error
import urllib.request

import pytest

from checkmate_agents.api import bundle, serve
from checkmate_agents.engine import start_run

from .conftest import DEMO


def test_bundle_has_charter_events_and_artifacts(ws):
    run_id = start_run(ws, DEMO)
    data = bundle(ws, run_id)
    assert data["run_id"] == run_id
    assert [r["name"] for r in data["charter"]["roles"]] == ["scope", "criteria", "risks"]
    kinds = [e["kind"] for e in data["events"]]
    assert kinds[0] == "run_started" and kinds[-1] == "awaiting_review"
    for e in data["events"]:
        if "artifact" in e["payload"]:
            assert e["payload"]["artifact"] in data["artifacts"]
    assert data["approval"]["state"] == "none"
    assert data["ledger_ok"]


@pytest.fixture
def server(ws):
    start_run(ws, DEMO)
    srv = serve(ws.root, 0, None)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def _post(url, body):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    return json.loads(urllib.request.urlopen(req).read())


def test_api_lists_runs_and_approves(server, ws):
    runs = json.loads(urllib.request.urlopen(f"{server}/api/runs").read())
    assert runs == [{"run_id": "run-0001", "status": "awaiting review"}]
    data = _post(f"{server}/api/runs/run-0001/decision", {"decision": "approve", "by": "Smith"})
    assert data["approval"]["state"] == "valid"
    assert data["approval"]["approver"] == "Smith"

    scope = ws.packet_dir("run-0001") / "scope.json"
    scope.write_text(scope.read_text().replace("29 days", "45 days"))
    data = json.loads(urllib.request.urlopen(f"{server}/api/runs/run-0001").read())
    assert data["approval"]["state"] == "void"
    with pytest.raises(urllib.error.HTTPError) as exc:
        _post(f"{server}/api/runs/run-0001/decision", {"decision": "release"})
    assert exc.value.code == 409


def test_api_rejects_unknown_decision_and_empty_note(server):
    for body in ({"decision": "ship it"}, {"decision": "send_back", "note": " "}, [1]):
        with pytest.raises(urllib.error.HTTPError) as exc:
            _post(f"{server}/api/runs/run-0001/decision", body)
        assert exc.value.code == 400


def test_api_refuses_foreign_host_origin_and_form_posts(server):
    port = server.rsplit(":", 1)[1]
    url = f"{server}/api/runs/run-0001/decision"
    cases = [
        ({"Host": "evil.example", "Content-Type": "application/json"}, 403),
        ({"Origin": "http://evil.example", "Content-Type": "application/json"}, 403),
        ({"Content-Type": "text/plain"}, 415),
    ]
    for headers, code in cases:
        req = urllib.request.Request(url, data=b'{"decision":"approve"}', headers=headers)
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req)
        assert exc.value.code == code
    ok = urllib.request.Request(f"{server}/api/runs", headers={"Host": f"localhost:{port}"})
    assert urllib.request.urlopen(ok).status == 200
