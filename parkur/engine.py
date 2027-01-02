"""Runs suites against models and stores every answer."""
import asyncio
import json
import re
import time
import uuid
from pathlib import Path

from . import colab, export, providers, scoring, store
from .i18n import DICTS, lang, tr

DIR = Path(__file__).parent / "suites"
ORDER = ["gorev", "guardrail", "turkce", "talimat", "uydurma", "bpb",
         "tasks", "guardrail-en", "english", "instructions", "hallucination", "bpb-en"]  # anything else in the folder comes after these
BUILTIN = {f.stem: json.loads(f.read_text("utf-8")) for f in
           sorted(DIR.glob("*.json"), key=lambda f: (ORDER.index(f.stem) if f.stem in ORDER else 99, f.stem))}
tasks = {}


def suites():
    own = [json.loads(r["body"]) | {"own": True} for r in store.q("SELECT body FROM suites ORDER BY created")]
    return list(BUILTIN.values()) + own


def suite(sid):
    return next((s for s in suites() if s["id"] == sid), None)


def cases(s):
    for g in s["groups"]:
        for c in g["cases"]:
            yield g, c


def instruction(g, extra):
    """The user's own system prompt comes first, then what the test itself needs."""
    return "\n\n".join(x for x in (extra, g.get("instruction")) if x)


def to_messages(g, c, extra=""):
    head = instruction(g, extra)
    out = [{"role": "system", "content": head}] if head else []
    for sh in g.get("shots", []):
        out += [{"role": "user", "content": sh["q"]}, {"role": "assistant", "content": sh["a"]}]
    return [*out, {"role": "user", "content": c["q"]}]


def labels(code):
    return ("Soru:", "Yanıt:") if code == "tr" else ("Question:", "Answer:")


def to_prompt(s, g, c, extra=""):
    """Plain text version for base models, which have no chat template."""
    ask, reply = labels(s.get("lang") or lang.get())
    parts = [head] if (head := instruction(g, extra)) else []
    parts += [f"{ask} {x['q']}\n{reply} {x['a']}" for x in g.get("shots", [])]
    return "\n\n".join([*parts, f"{ask} {c['q']}\n{reply}"])


def _save(run_id, mid, sid, cid, value, text, reason, stats):
    store.run("INSERT INTO results(run_id,model_id,suite_id,case_id,score,output,reason,stats) VALUES(?,?,?,?,?,?,?,?)",
              run_id, mid, sid, cid, value, text[:20000], reason, json.dumps(stats))


def _provider_default(run_id, mid):
    """The model refused our temperature and answered with its provider's own, which only shows once it answers."""
    r = store.one("SELECT config FROM runs WHERE id=?", run_id)
    cfg = json.loads(r["config"]) if r else {"models": []}
    for m in cfg["models"]:
        if m["id"] == mid and m["cond"]["temperature"] != "default":
            m["cond"]["temperature"] = "default"
            store.run("UPDATE runs SET config=? WHERE id=?", json.dumps(cfg, ensure_ascii=False), run_id)


async def _api_model(run_id, m, todo, setup):
    opts = json.loads(m["opts"])

    async def go(s, g, c):
        try:
            text, st = await providers.ask(m["provider_id"], m["model"], to_messages(g, c, setup["extra"]), temperature=setup["temperature"],
                                           max_tokens=g.get("max_tokens", 512) + 64, thinking=bool(opts.get("thinking")))
            if st.get("temperature") is None:
                _provider_default(run_id, m["id"])
            v, why = scoring.score(c["check"], text)
            if not v and st.get("finish") == "length":
                why += tr(" (cevap max token sınırında kesildi)")
            _save(run_id, m["id"], s["id"], c["id"], v, text, why, st)
        except providers.ProviderError as e:
            _save(run_id, m["id"], s["id"], c["id"], None, "", str(e), {})
        except Exception as e:
            _save(run_id, m["id"], s["id"], c["id"], None, "", tr("Beklenmeyen hata: {0}", type(e).__name__), {})
    await asyncio.gather(*(go(*t) for t in todo))


async def _colab_model(run_id, m, todo, setup):
    opts = json.loads(m["opts"])
    plain = bool(opts.get("base") or setup.get("same"))
    for kind in ("generate", "bpb"):
        part = [t for t in todo if (t[0].get("kind") == "bpb") == (kind == "bpb")]
        if not part:
            continue
        index, items = {}, []
        for s, g, c in part:
            i = f"{s['id']}/{c['id']}"
            index[i] = (s, g, c)
            items.append({"id": i, "text": c["q"]} if kind == "bpb" else
                         {"id": i, "messages": None if plain else to_messages(g, c, setup["extra"]), "prompt": to_prompt(s, g, c, setup["extra"]),
                          "max_tokens": g.get("max_tokens", 512), "stop": ["\n" + labels(s.get("lang") or lang.get())[0]] if plain else None})

        def got(r):
            if r.get("id") not in index:
                return
            s, g, c = index.pop(r["id"])
            if r.get("error"):
                _save(run_id, m["id"], s["id"], c["id"], None, "", r["error"], {})
            elif kind == "bpb":
                _save(run_id, m["id"], s["id"], c["id"], r["bpb"], "", tr("{0} token", r["tokens"]), {"usage": {"in": r["tokens"], "out": 0}})
            else:
                v, why = scoring.score(c["check"], r["text"])
                _save(run_id, m["id"], s["id"], c["id"], v, r["text"], why,
                      {"total": r["seconds"], "tps": round(r["tout"] / max(r["seconds"], .01), 1), "usage": {"in": r["tin"], "out": r["tout"]}})
        why = tr("Colab bu soruya cevap döndürmedi.")
        try:
            await colab.job(opts, items, got, kind)
        except colab.ColabError as e:
            why = str(e)
        for s, _, c in index.values():
            _save(run_id, m["id"], s["id"], c["id"], None, "", why, {})


def conditions(m, setup):
    """What a model really ran with. Races from before this was recorded get it worked out from the model options."""
    if "cond" in m:
        return m["cond"]
    o = m.get("opts") or {}
    if m["provider_id"] == "colab":  # Colab never samples: the same question always gets the same answer
        return {"prompt": "plain" if o.get("base") or setup.get("same") else "chat", "quant": o.get("quant", "4bit"),
                "rep": float(o.get("rep") or 1), "temperature": None}
    return {"prompt": "chat", "quant": None, "rep": None, "temperature": float(setup.get("temperature") or 0)}


def start(model_ids, suite_ids, temperature=0.0, extra="", same=False):
    """same: every Colab model gets the plain prompt and nobody samples, so only the models differ."""
    setup = {"temperature": float(temperature or 0), "extra": str(extra or "").strip()[:8000], "same": bool(same)}
    if not 0 <= setup["temperature"] <= 2:
        raise ValueError(tr("Temperature 0 ile 2 arasında olmalı."))
    if setup["same"]:
        setup["temperature"] = 0.0
    models = [m for i in dict.fromkeys(model_ids) if (m := store.one("SELECT * FROM models WHERE id=?", i))]
    chosen = [s for i in dict.fromkeys(suite_ids) if (s := suite(i))]
    plan = {}
    for m in models:
        is_colab = m["provider_id"] == "colab"
        plan[m["id"]] = [(s, g, c) for s in chosen for g, c in cases(s) if s.get("kind") != "bpb" or is_colab]
    models = [m for m in models if plan[m["id"]]]
    if not models:
        raise ValueError(tr("Seçimde çalışacak bir şey yok. Bits-per-byte testi yalnızca Colab modellerinde çalışır."))
    rid = uuid.uuid4().hex[:12]
    cfg = {"models": [{k: m[k] for k in ("id", "provider_id", "model", "label", "color")} |
                      {"opts": json.loads(m["opts"]), "total": len(plan[m["id"]])} for m in models],
           "suites": chosen, "setup": setup}
    for m in cfg["models"]:
        m["cond"] = conditions(m, setup)
    title = tr("{0} ve {1}", chosen[0]["name"], chosen[1]["name"]) if len(chosen) > 1 else chosen[0]["name"]
    title += f" +{len(chosen) - 2}" if len(chosen) > 2 else ""
    store.run("INSERT INTO runs(id,title,config,status,note,created,finished,beat) VALUES(?,?,?,?,?,?,?,?)", rid, title,
              json.dumps(cfg, ensure_ascii=False), "running", "", time.time(), None, time.time())

    async def watch(job):
        while True:
            await asyncio.sleep(1)
            store.run("UPDATE runs SET beat=? WHERE id=?", time.time(), rid)
            now = store.one("SELECT status FROM runs WHERE id=?", rid)
            if now and now["status"] == "stopped":  # another process thought we were gone, e.g. after sleep
                store.run("UPDATE runs SET status='running', note='' WHERE id=?", rid)
            if not now or now["status"] == "stopping":  # stopped or deleted from another process
                job.cancel()

    async def work():
        status, beat = "done", asyncio.create_task(watch(asyncio.current_task()))
        try:
            await providers.prime_prices({m["provider_id"] for m in models} - {"colab"})
            await asyncio.gather(*((_colab_model if m["provider_id"] == "colab" else _api_model)(rid, m, plan[m["id"]], setup) for m in models))
        except asyncio.CancelledError:
            status = "stopped"
        except Exception as e:
            status = "stopped"
            store.run("UPDATE runs SET note=? WHERE id=?", f"{type(e).__name__}", rid)
        finally:
            beat.cancel()
            store.run("UPDATE runs SET status=?, finished=? WHERE id=?", status, time.time(), rid)
            tasks.pop(rid, None)
    tasks[rid] = asyncio.create_task(work())
    return rid


def stop(rid):
    if rid in tasks:
        tasks[rid].cancel()
    else:
        store.run("UPDATE runs SET status='stopping' WHERE id=? AND status='running'", rid)


def own_check(answer):
    """`a | b` contains one of them, `=a` exact, `!a | b` must not appear, `/a/` regular expression."""
    if len(answer) > 2 and answer[0] == answer[-1] == "/":
        re.compile(answer[1:-1])
        return {"type": "regex", "value": answer[1:-1]}
    kind, field = {"=": ("exact", "any"), "!": ("absent", "none")}.get(answer[:1], ("contains", "any"))
    words = [x.strip() for x in (answer[1:] if kind != "contains" else answer).split("|") if x.strip()]
    return {"type": kind, field: words} if words else None


def own_suite(name, instruction, lines, sid=None):
    """One question per line: `question => rule`, see own_check."""
    out = []
    for n, line in enumerate([x for x in lines.splitlines() if x.strip()], 1):
        q, sep, a = line.rpartition("=>")
        try:
            check = own_check(a.strip())
        except re.error:
            raise ValueError(tr("{0}. satırdaki regex geçersiz.", n)) from None
        if not sep or not q.strip() or not check:
            raise ValueError(tr("{0}. satırda '=>' ile ayrılmış soru ve beklenen cevap olmalı.", n))
        out.append({"id": f"soru-{n}", "q": q.strip(), "check": check})
    if not out or not name.strip():
        raise ValueError(tr("Ad ve en az bir soru gerekli."))
    if len(out) > 500:
        raise ValueError(tr("En fazla 500 soru eklenebilir."))
    s = {"id": sid if sid and suite(sid) and suite(sid).get("own") else "own-" + uuid.uuid4().hex[:8], "lines": lines, "name": name.strip()[:60],
         "desc": tr("Kendi setin, {0} soru.", len(out)),
         "groups": [{"name": tr("Sorular"), "instruction": instruction.strip(), "max_tokens": 400, "cases": out}]}
    store.run("INSERT OR REPLACE INTO suites VALUES(?,?,?)", s["id"], json.dumps(s, ensure_ascii=False), time.time())
    return s


def import_suite(text):
    s = {"id": "own-" + uuid.uuid4().hex[:8], **export.read_suite(text)}
    if "lines" in s and len(s["groups"]) == 1:  # only trust the editable text if it means the same thing
        try:
            again = [own_check(x.rpartition("=>")[2].strip()) for x in s["lines"].splitlines() if x.strip()]
        except re.error:
            again = None
        if again != [c["check"] for _, c in cases(s)]:
            s.pop("lines")
    else:
        s.pop("lines", None)
    store.run("INSERT INTO suites VALUES(?,?,?)", s["id"], json.dumps(s, ensure_ascii=False), time.time())
    return s


def rescore(rid):
    """Apply the current rules to stored answers, leaving hand-made marks alone."""
    run = store.one("SELECT config FROM runs WHERE id=?", rid)
    if not run:
        raise ValueError(tr("Bu koşu silinmiş."))
    marks = ("Elle işaretlendi", "Asistan işaretledi")
    by_hand = {*marks, *(d.get(m, m) for d in DICTS.values() for m in marks)}
    cfg = json.loads(run["config"])
    by = {(s["id"], c["id"]): c.get("check") for s in cfg["suites"] for _, c in cases(s)}
    updated = 0
    for r in store.q("SELECT * FROM results WHERE run_id=? AND score IS NOT NULL ", rid):
        check = by.get((r["suite_id"], r["case_id"]))
        if check and r["reason"] not in by_hand:
            v, why = scoring.score(check, r["output"])
            if v != r["score"] or why != r["reason"]:
                store.run("UPDATE results SET score=?, reason=? WHERE id=?", v, why, r["id"])
                updated += 1
    return updated
