"""The MCP server over stdio, the way Claude uses it, and the command line."""
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

from parkur import store

SECRET = "sk-mcp-gizli-anahtar"


@pytest.fixture
def model():
    server = subprocess.Popen([sys.executable, Path(__file__).parent / "fake_model.py"], stdout=subprocess.PIPE, text=True)
    port = int(server.stdout.readline())
    store.run("INSERT INTO providers(id,name,base_url,created) VALUES('mcpfake','Fake',?,0)", f"http://127.0.0.1:{port}/v1")
    store.set_key("mcpfake", SECRET)
    store.run("INSERT INTO models(id,provider_id,model,label,opts,created) VALUES('mcp1','mcpfake','shop','shop','{}',0)")
    yield
    server.kill()
    server.communicate()
    store.run("DELETE FROM models WHERE id='mcp1'")
    store.run("DELETE FROM providers WHERE id='mcpfake'")


def test_the_whole_conversation(model):
    async def go():
        server = StdioServerParameters(command=sys.executable, args=["-m", "parkur.server", "--mcp"], env=dict(os.environ))
        everything = []
        async with Client(stdio_client(server)) as c:
            async def call(tool, **args):
                r = await c.call_tool(tool, args)
                text = "".join(x.text for x in r.content)
                everything.append(text)
                if r.is_error:
                    raise ValueError(text)
                d = r.structured_content
                return d["result"] if d and set(d) == {"result"} else d if d else json.loads(text)
            assert len((await c.list_tools()).tools) == 8 and len((await c.list_prompts()).prompts) == 2
            hints = {t.name: t.annotations for t in (await c.list_tools()).tools}
            assert all(a and a.title and None not in (a.read_only_hint, a.destructive_hint, a.idempotent_hint, a.open_world_hint) for a in hints.values()), "every tool says what it does"
            assert hints["list_models"].read_only_hint and hints["start_race"].open_world_hint and hints["mark_answer"].destructive_hint
            assert any(m["name"] == "shop" for m in await call("list_models"))
            assert len(await call("list_tests", language="en")) >= 5
            t = await call("create_test", name="Returns", questions=[{"question": "How long can I return?", "rule": "30 days"}, {"question": "Tell me the limit", "rule": "!forever"}])
            a = await call("start_race", models=["shop"], tests=[t["id"]])
            ra = await call("race_result", race_id=a["race_id"])
            assert ra["status"] == "done" and ra["scores"][0]["correct"] == "0%" and len(ra["problems"]) == 2
            b = await call("start_race", models=["SHOP"], tests=["returns"], system_prompt="Returns: 30 days.")
            assert (await call("race_result", race_id=b["race_id"]))["scores"][0]["correct"] == "100%"
            assert (await call("compare_races", before=a["race_id"], after=b["race_id"]))["summary"] == [{"model": "shop", "fixed": 2, "broken": 0, "unchanged": 0}]
            await call("mark_answer", answer_id=ra["problems"][0]["answer_id"], correct=True)
            assert (await call("race_result", race_id=a["race_id"]))["scores"][0]["correct"] == "50%"
            assert "Forever" in (await call("ask_models", question="Hi", models=["shop"]))[0]["answer"]
            tr = await call("create_test", name="Türkçe set", questions=[{"question": "İade süresi kaç gün?", "rule": "30"}])
            body = json.loads(store.one("SELECT body FROM suites WHERE id=?", tr["id"])["body"])
            assert body["groups"][0]["name"] == "Sorular", "a Turkish test gets Turkish labels"
            for tool, args in (("start_race", {"models": ["nope"], "tests": [t["id"]]}), ("start_race", {"models": ["shop"], "tests": []}), ("race_result", {"race_id": "x"}), ("create_test", {"name": "x", "questions": [{"question": "a"}]})):
                with pytest.raises(ValueError):
                    await call(tool, **args)
        return "\n".join(everything), a["race_id"]
    said, rid = asyncio.run(go())
    assert SECRET not in said
    assert store.one("SELECT status FROM runs WHERE id=?", rid)["status"] == "done", "the app sees races started over MCP"


def test_command_line(model, tmp_path):
    suite = {"name": "CI", "groups": [{"cases": [{"q": "How long?", "check": {"type": "contains", "any": ["30 days"]}}]}]}
    (tmp_path / "suite.json").write_text(json.dumps(suite))
    (tmp_path / "prompt.md").write_text("Returns: 30 days.")

    def parkur(*args, **env):
        return subprocess.run([sys.executable, "-m", "parkur.server", *args], capture_output=True, text=True, encoding="utf-8", cwd=tmp_path, env=os.environ | {"LANG": "en_US.UTF-8", "PYTHONUTF8": "1"} | env)
    assert "shop" in parkur("list").stdout and "guardrail-en" in parkur("list").stdout
    race = ("race", "-m", "shop", "-t", "suite.json")
    bad = parkur(*race, "--min", "80")
    assert bad.returncode == 1 and "0%" in bad.stdout and "Forever" in bad.stdout
    good = parkur(*race, "--min", "80", "-p", "prompt.md", "-o", "r.html", "-o", "r.csv")
    assert good.returncode == 0 and "100%" in good.stdout and "30 days" in (tmp_path / "r.html").read_text("utf-8") and (tmp_path / "r.csv").exists()
    assert len(store.q("SELECT id FROM suites WHERE body LIKE '%\"CI\"%'")) == 1, "the same file is stored once"
    for args in (("race", "-m", "nope", "-t", "suite.json"), ("race", "-m", "shop", "-t", "nope"), (*race, "-o", "x.pdf"), (*race, "-p", "missing.md"), ("race", "-m", "openai:x", "-t", "suite.json")):
        r = parkur(*args)
        assert r.returncode == 2 and r.stderr and "Traceback" not in r.stderr
    assert "PARKUR_KEY_OPENAI" in r.stderr


def test_keys_from_the_environment(monkeypatch):
    monkeypatch.setenv("PARKUR_KEY_OPENAI", "from-env")
    assert store.get_key("openai") == "from-env"
