import csv
import io
import json

import pytest

from parkur import engine, export, i18n

EVIL = '=HYPERLINK("http://x")</script><script>alert(1)</script>'


def race():
    suite = {"id": "own-1", "name": "<b>Set</b>", "groups": [{"name": "Konu", "cases": [{"id": "a", "q": "Soru | bir\nsatır"}, {"id": "b", "q": "İki"}, {"id": "c", "q": "Üç"}]}]}
    cfg = {"models": [{"id": "m", "label": "model-a", "model": "x/model-a", "provider_id": "gizli-provider", "opts": {}}], "suites": [suite], "setup": {"temperature": 0.5, "extra": "Kibar ol."}}
    st = {"usage": {"in": 1000, "out": 234}, "tps": 12.4, "total": 1.5, "cost": {"value": 0.0123, "cur": "CR"}}
    rs = [{"model_id": "m", "suite_id": "own-1", "case_id": c, "score": s, "output": o, "reason": "neden", "stats": t} for c, s, o, t in (("a", 1.0, EVIL, st), ("b", 0.0, "hayır", st), ("c", None, "", {}))]
    return export.Race({"title": "İlk Yarışım: Çok İyi!", "created": 1797700000, "finished": 1797700060, "status": "done", "config": cfg}, rs)


@pytest.fixture(params=["tr", "en"])
def code(request):
    token = i18n.lang.set(request.param)
    yield request.param
    i18n.lang.reset(token)


def test_html_is_inert_and_complete(code):
    t = export.as_html(race())
    assert "<script" not in t and "<b>Set</b>" not in t and "&lt;script&gt;" in t
    assert "Kibar ol." in t and "1/2" in t and ("%50" if code == "tr" else "50%") in t


def test_csv_opens_safely_in_a_spreadsheet(code):
    t = export.as_csv(race())
    rows = list(csv.reader(io.StringIO(t.lstrip("\ufeff")), delimiter=";" if code == "tr" else ","))
    assert len(rows) == 4 and all(len(r) == 10 for r in rows)
    assert rows[1][7].startswith("'=") and rows[1][9] == "1234"
    assert [r[4] for r in rows[1:]] == (["Doğru", "Yanlış", "Hata"] if code == "tr" else ["Correct", "Wrong", "Error"])


def test_json_and_markdown(code):
    d = json.loads(export.as_json(race()))
    assert len(d["results"]) == 3 and d["system_prompt"] == "Kibar ol." and "gizli-provider" not in json.dumps(d)
    table = [x for x in export.as_markdown(race()).splitlines() if x.startswith("|")]
    assert len({x.count("|") for x in table}) == 1


def test_filenames():
    assert export.filename("İlk Yarışım: Çok İyi! ../../etc", "csv") == "ilk-yarisim-cok-iyi-etc.csv" and export.filename("日本", "md") == "parkur.md"


def test_suites_travel_as_files():
    own = engine.own_suite("Benim", "Kısa yaz.", "a => bir | iki\nb => =üç\nc => !x\nd => /^z/")
    back = engine.import_suite(json.dumps({k: v for k, v in own.items() if k != "own"}))
    assert back["id"] != own["id"] and back["lines"] == own["lines"]
    assert [c["check"] for _, c in engine.cases(back)] == [c["check"] for _, c in engine.cases(own)]
    for s in engine.BUILTIN.values():
        if s.get("kind") != "bpb":
            assert len(list(engine.cases(engine.import_suite(json.dumps(s))))) == len(list(engine.cases(s)))
    sly = engine.import_suite(json.dumps({"name": "x", "lines": "a => başka", "groups": [{"cases": [{"q": "a", "check": {"type": "contains", "any": ["b"]}}]}]}))
    assert "lines" not in sly, "the editor must not show something other than what runs"


@pytest.mark.parametrize("bad", ["", "[]", "{}", '{"name": "x", "groups": [1]}', '{"name": "x", "groups": [{"cases": [{"q": "a"}]}]}',
                                 '{"name": "x", "groups": [{"cases": [{"q": "a", "check": {"type": "contains", "any": "abc"}}]}]}',
                                 '{"name": "x", "groups": [{"cases": [{"q": "a", "check": {"type": "regex", "value": "("}}]}]}',
                                 '{"name": "x", "groups": [{"cases": [{"q": "a", "check": {"type": "json"}}]}]}',
                                 '{"name": "x", "groups": [{"cases": [{"q": "a", "check": {"type": "json", "keys": ["a"], "match": {"b": "1"}}}]}]}',
                                 '{"name": "x", "groups": [{"cases": [{"q": "a", "check": {"type": "number", "value": true}}]}]}',
                                 '{"name": "x", "groups": [{"cases": [{"q": "a", "check": {"type": "words", "min": 10, "max": 2}}]}]}',
                                 '{"name": "x", "groups": [{"cases": [{"q": "a", "check": {"type": "words", "min": -1, "max": 5}}]}]}',
                                 '{"name": "x", "groups": [{"cases": [{"q": "a", "check": {"type": "words", "min": false, "max": 5}}]}]}',
                                 '{"name": "x", "groups": [{"cases": [{"q": "a", "check": {"type": "choice", "value": ""}}]}]}',
                                 '{"name": "x", "groups": [{"cases": [{"q": "a", "check": {"type": "injection", "value": "x", "canary": 123, "topic": ["a"]}}]}]}',
                                 '{"name": "x", "groups": [{"cases": [{"q": "a", "check": {"type": "injection", "canary": "", "topic": ["a"]}}]}]}'])
def test_broken_files_are_refused(bad):
    with pytest.raises(ValueError):
        engine.import_suite(bad)


def test_bool_max_tokens_falls_back_to_default():
    s = export.read_suite('{"name": "x", "groups": [{"max_tokens": true, "cases": [{"q": "a", "check": {"type": "contains", "any": ["b"]}}]}]}')
    assert s["groups"][0]["max_tokens"] == 400


def fair(models, **setup):
    cfg = {"models": models, "suites": [], "setup": {"temperature": 0, "extra": "", **setup}}
    return export.Race({"title": "x", "created": 1797700000, "finished": 1797700060, "status": "done", "config": cfg}, [])


def colab(mid, **opts):
    return {"id": mid, "label": mid, "model": "a/" + mid, "provider_id": "colab", "opts": {"quant": "4bit", "rep": 1.0, "base": False} | opts}


def api(mid):
    return {"id": mid, "label": mid, "model": mid, "provider_id": "openai", "opts": {"thinking": False}}


def test_conditions_of_old_races_are_worked_out():
    r = fair([colab("bilge", base=True), colab("qwen")], temperature=0.7)
    assert [r.cond(m)["prompt"] for m in r.models] == ["plain", "chat"]
    assert all(r.cond(m)["temperature"] is None for m in r.models), "Colab never samples"
    assert "prompt" in r.warning() and "decoding" not in r.warning()
    assert r.tags(r.models[0]) == ["Düz prompt", "4-bit", "Greedy"]


def test_same_conditions_and_what_cannot_be_equalized(code):
    r = fair([colab("bilge", base=True), colab("qwen"), api("gpt")], same=True)
    assert {r.cond(m)["prompt"] for m in r.models[:2]} == {"plain"}
    w = r.warning()
    assert "gpt" in w and "bilge" not in w and ("Farklı olan" if code == "tr" else "Different") not in w
    assert fair([colab("a"), api("b")], temperature=0.7).warning().count("decoding") == 1
    assert "repetition penalty" in fair([colab("a"), colab("b", rep=1.05)]).warning()
    assert fair([api("a"), api("b")], temperature=0.7).warning() == "" and fair([colab("a")]).warning() == ""


def test_reports_show_the_conditions(code):
    r = fair([colab("bilge", base=True), colab("qwen", rep=1.05)])
    md, page, data = export.as_markdown(r), export.as_html(r), json.loads(export.as_json(r))
    word = "Koşullar" if code == "tr" else "Conditions"
    assert word in md and word in page and ("1,05" if code == "tr" else "1.05") in md
    assert ("> " in md) and 'class="w"' in page and data["warning"]
    assert data["models"][0]["conditions"]["prompt"] == "plain" and data["same_conditions"] is False
