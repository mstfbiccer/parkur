"""Parkur in a terminal or in CI: `parkur list` and `parkur race`. The desktop app uses the same code and shows the same races."""
import argparse
import asyncio
import json
import os
import sys
import time
import uuid
from pathlib import Path

from . import colab, engine, export, providers, store
from .i18n import DICTS, lang, tr

PRESET = {p["id"]: p for p in providers.PRESETS + providers.LOCAL}


def _model(name):
    """A model from the line-up by name, or provider:model, which joins the line-up on its own."""
    have = store.q("SELECT * FROM models ORDER BY created")
    if m := next((m for m in have if name in (m["label"], m["id"], f"{m['provider_id']}:{m['model']}")), None):
        return m["id"]
    pid, _, model = name.partition(":")
    if pid not in PRESET or not model:
        raise ValueError(tr("{0} kadroda yok. provider:model biçiminde yazabilirsin, örneğin openai:gpt-6.2-sol.", name))
    if not PRESET[pid].get("local") and not store.get_key(pid):
        raise ValueError(tr("{0} için anahtar yok. Uygulamadan bağla ya da {1} ortam değişkenine yaz.", PRESET[pid]["name"], store.key_variable(pid)))
    if not store.one("SELECT 1 FROM providers WHERE id=?", pid):
        store.run("INSERT INTO providers VALUES(?,?,?,?)", pid, PRESET[pid]["name"], PRESET[pid]["base_url"], time.time())
    mid = uuid.uuid4().hex[:10]
    store.run("INSERT INTO models VALUES(?,?,?,?,?,?,?)", mid, pid, model, model.split("/")[-1], len(have) % 8, '{"thinking": false}', time.time())
    return mid


def _test(name):
    have = engine.suites()
    if s := next((s for s in have if name == s["id"] or name.lower() == s["name"].lower()), None):
        return s["id"]
    path = Path(name)
    if not path.is_file():
        raise ValueError(tr("{0} adında bir test ya da dosya yok. `parkur list` ile bak.", name))
    s = export.read_suite(path.read_text("utf-8"))
    same = next((o for o in have if str(o["id"]).startswith("own-") and o["name"] == s["name"] and o["groups"] == s["groups"]), None)
    return same["id"] if same else engine.import_suite(path.read_text("utf-8"))["id"]


def _list(_):
    print(tr("Modeller"))
    for m in store.q("SELECT * FROM models ORDER BY created"):
        print(f"  {m['label']:<34} {m['provider_id']}:{m['model']}")
    print("\n" + tr("Testler"))
    for s in engine.suites():
        print(f"  {s['id']:<34} {s['name']} ({sum(1 for _ in engine.cases(s))})")
    return 0


async def _race(a):
    extra = Path(a.prompt).read_text("utf-8") if a.prompt else ""
    outputs = [Path(p) for p in a.output]
    for p in outputs:
        if p.suffix[1:].lower() not in export.FORMATS:
            raise ValueError(tr("{0}: dosya uzantısı html, csv, md ya da json olmalı.", p.name))
    models, tests = [_model(m) for m in a.model], [_test(t) for t in a.test]
    rid = engine.start(models, tests, a.temperature, extra, a.same)
    task, shown = engine.tasks[rid], 0
    try:
        while not task.done():
            await asyncio.wait({task}, timeout=.5)
            n = store.one("SELECT count(*) n FROM results WHERE run_id=?", rid)["n"]
            if n != shown and sys.stderr.isatty():
                print("\r" + tr("{0} cevap geldi", n), end="", file=sys.stderr, flush=True)
            shown = n
    except asyncio.CancelledError:
        engine.stop(rid)
        await asyncio.wait({task}, timeout=3)
        raise
    if sys.stderr.isatty():
        print("\r" + " " * 40 + "\r", end="", file=sys.stderr)
    run = store.one("SELECT * FROM runs WHERE id=?", rid)
    if not run:
        raise ValueError(tr("Bu koşu silinmiş."))
    rows = [r | {"stats": json.loads(r["stats"])} for r in store.q("SELECT * FROM results WHERE run_id=? ORDER BY id", rid)]
    race = export.Race(run | {"config": json.loads(run["config"])}, rows)
    for p in outputs:
        p.write_text(export.FORMATS[p.suffix[1:].lower()](race), "utf-8", newline="")
    if warning := race.warning():
        print(warning + "\n", file=sys.stderr)
    low, errors = [], sum(r["score"] is None for r in rows)
    width = max(len(m["label"]) for m in race.models)
    for m in sorted(race.models, key=lambda m: -(race.rate(m) or 0)):
        st, rate = race.stats(m), race.rate(m)
        print(f"{m['label']:<{width}}  {race.percent(m):>5}  {st['cost']}")
        if a.min is not None and (rate is None or rate * 100 < a.min):
            low.append(m["label"])
    for s in race.suites:
        for g, c in engine.cases(s):
            for m in race.models:
                r = race.by.get((m["id"], s["id"], c["id"]))
                if r and not r["score"]:
                    print(f"\n{race.verdict(r)}: {m['label']}, {g['name']}\n  {' '.join(c['q'].split())[:160]}\n  {' '.join(r['output'].split())[:160] or '-'}\n  {r['reason']}")
    if run["status"] != "done" or errors:
        print("\n" + tr("{0} soru cevapsız kaldı, sonuç eksik.", errors or sum(m["total"] for m in race.models) - len(rows)), file=sys.stderr)
        return 2
    if low:
        print("\n" + tr("Puanı {0} altında kalan: {1}", f"{a.min:g}", ", ".join(low)), file=sys.stderr)
        return 1
    return 0


def _load_race(rid):
    store.sweep()
    run = store.one("SELECT * FROM runs WHERE id=?", rid)
    if not run:
        raise ValueError(tr("Bu koşu silinmiş."))
    rows = [r | {"stats": json.loads(r["stats"])} for r in store.q("SELECT * FROM results WHERE run_id=? ORDER BY id", rid)]
    return export.Race(run | {"config": json.loads(run["config"])}, rows)


def _compare(a):
    x, y = _load_race(a.before), _load_race(a.after)
    if "running" in (x.run["status"], y.run["status"]):
        raise ValueError(tr("İki yarış da bitmiş olmalı."))
    pairs = [(m, n) for m in x.models for n in y.models if m["id"] == n["id"]]
    suites = [s for s in x.suites if s["id"] in {z["id"] for z in y.suites} and s.get("kind") != "bpb"]
    if not pairs or not suites:
        raise ValueError(tr("Bu iki yarışta ortak model ve test yok."))
    width = max(len(m["label"]) for m, _ in pairs)
    changed, broken_total = [], 0
    for m, _ in pairs:
        fixed = broken = same = 0
        for s in suites:
            for g, c in engine.cases(s):
                r1, r2 = (r.by.get((m["id"], s["id"], c["id"])) for r in (x, y))
                if not r1 or not r2 or r1["score"] is None or r2["score"] is None:
                    continue
                if bool(r1["score"]) == bool(r2["score"]):
                    same += 1
                    continue
                fixed, broken = fixed + bool(r2["score"]), broken + bool(r1["score"])
                changed.append((m["label"], f"{s['name']}: {g['name']}", c["q"], bool(r2["score"]), r1["output"], r2["output"]))
        broken_total += broken
        print(f"{m['label']:<{width}}  +{fixed}  -{broken}  ={same}")
    for label, topic, q, is_fixed, out1, out2 in changed:
        tag = tr("Düzeldi") if is_fixed else tr("Bozuldu")
        print(f"\n{tag}: {label}, {topic}\n  {' '.join(q.split())[:160]}\n  - {' '.join(out1.split())[:140] or '-'}\n  + {' '.join(out2.split())[:140] or '-'}")
    return 1 if broken_total else 0


def _rescore(a):
    n = engine.rescore(a.run_id)
    print(tr("{0} cevap yeniden puanlandı.", n))
    return 0


def main(argv):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(errors="replace")  # older Windows consoles cannot show every letter
    code = (os.getenv("LC_ALL") or os.getenv("LC_MESSAGES") or os.getenv("LANG") or "")[:2]
    lang.set(code if code == "tr" or code in DICTS else "en")
    p = argparse.ArgumentParser(prog="parkur", description=tr("Dil modellerini aynı testlerde yarıştırır. Komutsuz çalıştırırsan pencere açılır."))
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help=tr("kadrodaki modelleri ve testleri göster"))
    r = sub.add_parser("race", help=tr("yarış başlat"), epilog=tr("Çıkış kodu: 0 geçti, 1 puan --min altında, 2 cevap alınamadı ya da komut hatalı."))
    r.add_argument("-m", "--model", action="append", required=True, help=tr("kadrodaki ad ya da provider:model, tekrarlanabilir"))
    r.add_argument("-t", "--test", action="append", required=True, help=tr("test adı ya da JSON dosyası, tekrarlanabilir"))
    r.add_argument("-p", "--prompt", metavar="FILE", help=tr("system prompt’un olduğu dosya"))
    r.add_argument("-o", "--output", metavar="FILE", action="append", default=[], help=tr("rapor: html, csv, md ya da json, tekrarlanabilir"))
    r.add_argument("--min", type=float, metavar="0-100", help=tr("her modelin alması gereken en düşük yüzde"))
    r.add_argument("--temperature", type=float, default=0.0, help=tr("API modelleri için, Colab modelleri her zaman greedy koşar"))
    r.add_argument("--same", action="store_true", help=tr("herkes aynı koşulda: Colab modelleri düz prompt ile koşar, temperature herkes için 0 olur"))
    c = sub.add_parser("compare", help=tr("iki yarışı karşılaştır"), epilog=tr("Çıkış kodu: 0 bozulan yok, 1 bozulan cevap var, 2 komut hatalı."))
    c.add_argument("before", help=tr("önceki yarışın id'si"))
    c.add_argument("after", help=tr("sonraki yarışın id'si"))
    rs = sub.add_parser("rescore", help=tr("bir yarışı güncel kurallarla yeniden puanla"))
    rs.add_argument("run_id", help=tr("yarışın id'si"))
    a = p.parse_args(argv)
    try:
        return {"list": _list, "compare": _compare, "rescore": _rescore}[a.command](a) if a.command != "race" else asyncio.run(_race(a))
    except (ValueError, OSError, providers.ProviderError, colab.ColabError) as e:
        print(e, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
