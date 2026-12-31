import json
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from parkur import colab, providers, store
from parkur.server import app

SECRET = "sk-cok-gizli-anahtar-123"
seen = {"fail": 0, "auth": []}


def reply(req: httpx.Request):
    seen["auth"].append((req.url.host, req.headers.get("authorization")))
    if req.url.path.endswith("/models"):
        if req.headers.get("authorization") != f"Bearer {SECRET}":
            return httpx.Response(401, json={"error": {"message": "bad key"}})
        return httpx.Response(200, json={"data": [{"id": "model-a", "pricing": {"prompt": "0.000001", "completion": "0.000002"}}, {"id": "x-embed"}]})
    body = json.loads(req.content)
    seen.setdefault("bodies", []).append(body)
    if "temperature" in body and body["model"].startswith("titiz"):
        return httpx.Response(400, json={"error": {"message": "temperature is not supported"}})
    if seen["fail"]:
        seen["fail"] -= 1
        return httpx.Response(503, headers={"retry-after": "0"}, json={"error": {"message": "dolu"}})
    parts = [{"choices": [{"delta": {"content": "Cevap: "}}]}, {"choices": [{"delta": {"content": "35"}, "finish_reason": "stop"}]},
             {"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 4}}]
    return httpx.Response(200, text=": keep-alive\n\n" + "".join(f"data: {json.dumps(p)}\n\n" for p in parts) + "data: [DONE]\n\n")


@pytest.fixture(scope="module")
def web():
    providers.client = httpx.AsyncClient(transport=httpx.MockTransport(reply))
    with TestClient(app, base_url="http://localhost:8350", headers={"content-type": "application/json"}) as c:
        yield c


def add(web, pid, name, **opts):
    return web.post("/api/models", json={"provider_id": pid, "model": name, "opts": opts}).json()["id"]


def finish(web, models, suites):
    rid = web.post("/api/runs", json={"models": models, "suites": suites}).json()["id"]
    for _ in range(200):
        run = web.get(f"/api/runs/{rid}").json()
        if run["status"] != "running":
            return run
        time.sleep(.05)
    raise AssertionError("run did not finish")


def test_only_this_computer_may_call(web):
    assert web.get("/api/state", headers={"origin": "http://evil.example"}).status_code == 403
    assert web.get("/api/state", headers={"host": "evil.example"}).status_code == 403
    assert web.post("/api/runs", content="x=1", headers={"content-type": "text/plain"}).status_code == 415
    assert "script-src 'self'" in web.get("/").headers["content-security-policy"]


def test_wrong_key_is_refused_and_not_stored(web):
    assert web.post("/api/providers", json={"id": "openai", "key": "sk-yanlis-anahtar"}).status_code == 400
    assert store.get_key("openai") == ""


def test_key_is_stored_but_never_sent_to_the_page(web):
    r = web.post("/api/providers", json={"id": "openai", "key": SECRET, "base_url": "https://evil.example/v1"})
    assert r.status_code == 200
    assert store.get_key("openai") == SECRET
    assert all(h == "api.openai.com" for h, _ in seen["auth"]), "a preset's address must not be replaceable"
    for path in ("/api/state", "/api/providers/openai/models", "/api/colab"):
        assert SECRET not in web.get(path).text
    # Read it in another process: on POSIX, closing the file here would drop the locks SQLite holds on it
    found = subprocess.run([sys.executable, "-c", "import sys, pathlib; print(any(sys.argv[2].encode() in f.read_bytes() for f in pathlib.Path(sys.argv[1]).glob('parkur.db*')))",
                            store.HOME, SECRET], capture_output=True, text=True).stdout.strip()
    assert found == "False"


def test_run_scores_retries_and_costs(web):
    seen["fail"] = 2
    run = finish(web, [add(web, "openai", "model-a")], ["gorev"])
    by = {r["case_id"]: r for r in run["results"]}
    assert len(by) == 12 and by["para-ustu"]["score"] == 1 and by["yol"]["score"] == 0
    assert by["yol"]["stats"]["cost"]["value"] == pytest.approx(18e-6)
    web.post(f"/api/results/{by['yol']['id']}", json={"ok": True})
    again = {r["case_id"]: r for r in web.get(f"/api/runs/{run['id']}").json()["results"]}
    assert again["yol"]["score"] == 1


def test_unsupported_parameters_are_dropped(web):
    run = finish(web, [add(web, "openai", "titiz")], ["gorev"])
    assert all(r["score"] is not None for r in run["results"])


def test_chat_streams(web):
    mid = web.get("/api/state").json()["models"][0]["id"]
    r = web.post("/api/chat", json={"model_id": mid, "messages": [{"role": "user", "content": "merhaba"}]})
    parts = [json.loads(x) for x in r.text.splitlines()]
    assert "".join(p.get("text", "") for p in parts) == "Cevap: 35" and "stats" in parts[-1]


@pytest.mark.skipif(sys.platform == "win32", reason="Google's colab tool needs macOS or Linux")
def test_colab(web):
    mid = add(web, "colab", "kurum/Model-base", base=True, rep=1.05)
    off = finish(web, [mid], ["gorev"])
    assert all(r["score"] is None for r in off["results"]), "without a GPU every case is an error, not a zero"
    for _ in range(2):
        assert web.post("/api/colab/start", json={"gpu": "T4"}).status_code == 200
    calls = (Path(store.HOME) / "colab-calls").read_text().split()
    assert calls.count("new") == 1, "a second start would open and bill a second GPU"
    run = finish(web, [mid], ["gorev", "bpb"])
    assert len(run["results"]) == 16 and all(r["score"] is not None for r in run["results"])
    web.post("/api/colab/stop", json={})
    assert colab.state["gpu"] is None


@pytest.mark.skipif(sys.platform == "win32", reason="Google's colab tool needs macOS or Linux")
def test_same_conditions_for_everyone(web):
    web.post("/api/providers", json={"id": "openai", "key": SECRET})
    chat, other = add(web, "colab", "kurum/Sohbet-modeli"), add(web, "openai", "model-b")
    assert web.post("/api/colab/start", json={"gpu": "T4"}).status_code == 200
    prompts = Path(store.HOME) / "colab-prompts"
    prompts.unlink(missing_ok=True)
    seen["bodies"] = []
    rid = web.post("/api/runs", json={"models": [chat, other], "suites": ["gorev"], "temperature": 0.7, "same": True}).json()["id"]
    for _ in range(200):
        run = web.get(f"/api/runs/{rid}").json()
        if run["status"] != "running":
            break
        time.sleep(.05)
    web.post("/api/colab/stop", json={})
    assert set(prompts.read_text().split()) == {"plain"}, "the base box is overruled for this race"
    assert seen["bodies"] and all(b["temperature"] == 0 for b in seen["bodies"])
    assert run["config"]["setup"] == {"temperature": 0.0, "extra": "", "same": True}, "Tekrar koş sends the setup back as it is"
    assert run["conditions"][chat] == ["Düz prompt", "4-bit", "Greedy"] and run["conditions"][other][-1] == "Temperature 0"
    assert "eşitlenemez" in run["warning"] and "Farklı olan" not in run["warning"]
    assert web.get(f"/api/runs/{rid}?after=1").json()["config"] is None


def test_refused_temperature_is_not_shown_as_zero(web):
    providers._dropped.clear()
    web.post("/api/providers", json={"id": "openai", "key": SECRET})
    picky, other = add(web, "openai", "titiz-2"), add(web, "openai", "model-d")
    run = finish(web, [picky, other], ["talimat"])
    assert all(r["score"] is not None for r in run["results"]), "the question is asked again without a temperature"
    assert run["conditions"][picky][-1] == "Temperature: provider varsayılanı" and run["conditions"][other][-1] == "Temperature 0"
    assert "Farklı olan: decoding" in run["warning"]
    late = web.get(f"/api/runs/{run['id']}?after=1").json()
    assert late["conditions"] == run["conditions"] and late["warning"] == run["warning"], "it only becomes known while the race runs"


def test_colab_rejects_code_in_names(web):
    assert web.post("/api/models", json={"provider_id": "colab", "model": 'a/b"); import os #'}).status_code == 400


def test_own_suite(web):
    bad = web.post("/api/suites", json={"name": "Benim", "lines": "soru cevapsız"})
    assert bad.status_code == 400 and "1. satır" in bad.json()["error"]
    sid = web.post("/api/suites", json={"name": "Benim", "lines": "Kaç? => 35 | otuz beş"}).json()["id"]
    mid = web.get("/api/state").json()["models"][0]["id"]
    assert finish(web, [mid], [sid])["results"][0]["score"] == 1


def test_own_rules_and_editing(web):
    lines = "a => /^Cevap/\nb => =Cevap: 35\nc => !otuz | kırk\nd => =yanlış"
    sid = web.post("/api/suites", json={"name": "Kurallar", "lines": lines}).json()["id"]
    mid = web.get("/api/state").json()["models"][0]["id"]
    assert [r["score"] for r in sorted(finish(web, [mid], [sid])["results"], key=lambda r: r["case_id"])] == [1, 1, 1, 0]
    assert web.post("/api/suites", json={"id": sid, "name": "Yeni ad", "lines": "a => 35"}).json()["id"] == sid
    assert [s["name"] for s in web.get("/api/state").json()["suites"] if s["id"] == sid] == ["Yeni ad"]
    assert web.post("/api/suites", json={"id": "gorev", "name": "x", "lines": "a => 35"}).json()["id"] != "gorev", "built-in suites stay as they are"
    assert web.post("/api/suites", json={"name": "x", "lines": "a => /(/"}).status_code == 400


def test_own_system_prompt_and_temperature(web):
    mid = web.get("/api/state").json()["models"][0]["id"]
    seen["bodies"] = []
    web.post("/api/runs", json={"models": [mid], "suites": ["talimat"], "temperature": 0.7, "extra": "Kısa yaz."})
    time.sleep(.5)
    assert seen["bodies"] and all(b["temperature"] == 0.7 and b["messages"][0]["content"].startswith("Kısa yaz.\n\n") for b in seen["bodies"])
    assert web.post("/api/runs", json={"models": [mid], "suites": ["talimat"], "temperature": 9}).status_code == 400


def test_removing_a_provider_removes_its_key(web):
    web.request("DELETE", "/api/providers/openai")
    assert store.get_key("openai") == ""
