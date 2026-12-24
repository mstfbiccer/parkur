import json
import os
import subprocess
import sys

import pytest

from parkur import engine, store


def _seed(rid, scores_and_outputs, status="done"):
    suite = {
        "id": "cmp-s",
        "name": "CMP",
        "groups": [{"name": "G", "cases": [
            {"id": "c1", "q": "Q1", "check": {"type": "contains", "any": ["yes"]}},
            {"id": "c2", "q": "Q2", "check": {"type": "contains", "any": ["ok"]}},
        ]}],
    }
    cfg = {
        "models": [{"id": "m1", "provider_id": "openai", "model": "gpt", "label": "gpt", "color": 0, "opts": {}, "total": 2}],
        "suites": [suite],
        "setup": {"temperature": 0.0, "extra": "", "same": False},
    }
    store.run("INSERT OR REPLACE INTO runs(id,title,config,status,note,created,finished,beat) VALUES(?,?,?,?,?,?,?,?)",
              rid, "CMP", json.dumps(cfg), status, "", 1.0, 2.0, 2.0)
    store.run("DELETE FROM results WHERE run_id=?", rid)
    for cid, sc, out, reason in scores_and_outputs:
        store.run("INSERT INTO results(run_id,model_id,suite_id,case_id,score,output,reason,stats) VALUES(?,?,?,?,?,?,?,?)",
                  rid, "m1", "cmp-s", cid, sc, out, reason, "{}")


def _cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "parkur.server", *args],
        capture_output=True, text=True, encoding="utf-8",
        env=os.environ | {"LANG": "en_US.UTF-8", "PYTHONUTF8": "1"},
    )


def test_cli_compare():
    _seed("run-a", [("c1", 0.0, "no", "missing"), ("c2", 1.0, "ok", "found")])
    _seed("run-b", [("c1", 1.0, "yes", "found"), ("c2", 1.0, "ok", "found")])
    _seed("run-c", [("c1", 1.0, "yes", "found"), ("c2", 0.0, "bad", "missing")])
    try:
        good = _cli("compare", "run-a", "run-b")
        assert good.returncode == 0 and "+1" in good.stdout and "-0" in good.stdout and "Fixed" in good.stdout
        bad = _cli("compare", "run-b", "run-c")
        assert bad.returncode == 1 and "-1" in bad.stdout and "Broken" in bad.stdout
        missing = _cli("compare", "run-a", "nope")
        assert missing.returncode == 2 and missing.stderr
    finally:
        for rid in ("run-a", "run-b", "run-c"):
            store.run("DELETE FROM runs WHERE id=?", rid)


def test_cli_rescore_preserves_manual_marks():
    _seed("run-r", [("c1", 0.0, "yes", "old rule"), ("c2", 0.0, "ok", "Marked by hand")])
    try:
        r = _cli("rescore", "run-r")
        assert r.returncode == 0 and "1 answer rescored." in r.stdout
        rows = {x["case_id"]: x for x in store.q("SELECT case_id, score, reason FROM results WHERE run_id=?", "run-r")}
        assert rows["c1"]["score"] == 1.0 and rows["c2"]["score"] == 0.0 and rows["c2"]["reason"] == "Marked by hand"
        assert _cli("rescore", "nope").returncode == 2
        with pytest.raises(ValueError):
            engine.rescore("nope")
    finally:
        store.run("DELETE FROM runs WHERE id=?", "run-r")
