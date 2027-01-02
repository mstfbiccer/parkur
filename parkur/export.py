"""Turns a race into a file people can open, send or analyse, and checks suites that come in as files."""
import csv
import html
import io
import json
import math
import re
import time

from . import engine
from .i18n import lang, tr

CHECKS = {"number": {"value"}, "choice": {"value"}, "contains": {"any"}, "exact": {"any"}, "regex": {"value"}, "words": {"min", "max"}, "json": set(),
          "absent": {"none"}, "injection": {"canary", "topic"}, "refuse": set(), "comply": {"any"}}


def filename(title, ext):
    plain = title.lower().translate(str.maketrans("çğıöşü", "cgiosu")).replace("i̇", "i")
    return (re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:60] or "parkur") + "." + ext


def num(v, digits=0):
    s = f"{v:,.{digits}f}"
    return s.translate(str.maketrans(",.", ".,")) if lang.get() == "tr" else s


class Race:
    def __init__(self, run, results):
        self.run, self.cfg = run, run["config"]
        self.models, self.suites = self.cfg["models"], self.cfg["suites"]
        self.by = {(r["model_id"], r["suite_id"], r["case_id"]): r for r in results}

    def of(self, m, s, g=None):
        return [r for gg in s["groups"] if g is None or gg is g for c in gg["cases"] if (r := self.by.get((m["id"], s["id"], c["id"])))]

    def cell(self, m, s, g):
        rs = [r for r in self.of(m, s, g) if r["score"] is not None]
        if not rs:
            return "–"
        total = sum(r["score"] for r in rs)
        return f"{num(total / len(rs), 2)} BPB" if s.get("kind") == "bpb" else f"{total:g}/{len(rs)}"

    def rate(self, m):
        rs = [r["score"] for s in self.suites if s.get("kind") != "bpb" for r in self.of(m, s) if r["score"] is not None]
        return sum(rs) / len(rs) if rs else None

    def percent(self, m):
        v = self.rate(m)
        return "–" if v is None else (f"%{v * 100:.0f}" if lang.get() == "tr" else f"{v * 100:.0f}%")

    def stats(self, m):
        st = [r["stats"] for s in self.suites for r in self.of(m, s) if r["stats"].get("usage")]
        tps = [x["tps"] for x in st if x.get("tps")]
        costs = [x["cost"] for x in st if x.get("cost")]
        value = sum(c["value"] for c in costs)
        cost = "–" if not costs else (f"${num(value, 5)}" if costs[0]["cur"] == "$" else f"{num(value, 5)} {costs[0]['cur']}")
        return {"tps": num(sum(tps) / len(tps)) if tps else "–", "tokens": num(sum(x["usage"]["in"] + x["usage"]["out"] for x in st)), "cost": cost}

    def verdict(self, r):
        return tr("Hata") if r["score"] is None else tr("Doğru") if r["score"] else tr("Yanlış")

    def date(self):
        return time.strftime("%d.%m.%Y" if lang.get() == "tr" else "%Y-%m-%d", time.localtime(self.run["created"]))

    def setup(self):
        s = self.cfg.get("setup") or {}
        return s.get("temperature") or 0, s.get("extra") or ""

    @property
    def same(self):
        return bool((self.cfg.get("setup") or {}).get("same"))

    def cond(self, m):
        return engine.conditions(m, self.cfg.get("setup") or {})

    def tags(self, m):
        """The conditions of one model in a few words, for the page and the reports."""
        c, dec = self.cond(m), lambda v: f"{v:g}".replace(".", "," if lang.get() == "tr" else ".")
        out = [tr("Düz prompt") if c["prompt"] == "plain" else tr("Chat template")]
        if c["quant"]:
            out.append("4-bit" if c["quant"] == "4bit" else tr("Tam hassasiyet"))
        if c["rep"] and c["rep"] != 1:
            out.append(tr("Repetition penalty {0}", dec(c["rep"])))
        t = c["temperature"]  # None: Colab, "default": the model refused the race's temperature
        out.append(tr("Greedy") if t is None else tr("Varsayılan temperature") if t == "default" else tr("Temperature {0}", dec(t)))
        return out

    def warning(self):
        """Empty when the models ran under the same conditions; otherwise says what differed."""
        if len(self.models) < 2:
            return ""
        local = [self.cond(m) for m in self.models if m["provider_id"] == "colab"]
        api = [m["label"] for m in self.models if m["provider_id"] != "colab"]
        names = {"prompt": tr("prompt biçimi"), "quant": tr("quantization"), "rep": tr("repetition penalty")}
        differ = [v for k, v in names.items() if len({json.dumps(c[k]) for c in local}) > 1]
        if len({c["temperature"] or 0 for c in map(self.cond, self.models)}) > 1:
            differ.append(tr("decoding"))
        out = [tr("Modeller aynı koşulda koşmadı. Farklı olan: {0}.", ", ".join(differ))] if differ else []
        if local and api:
            out.append(tr("API modelleri chat template ile ve provider’ın kendi donanımında koşar, bunlar eşitlenemez: {0}.", ", ".join(api)))
        return " ".join(out)


def as_json(race):
    """Everything, for scripts. Keys and server addresses are never part of a race, so they cannot end up here."""
    temperature, extra = race.setup()
    return json.dumps({
        "app": "parkur", "version": 1, "title": race.run["title"], "created": race.run["created"], "finished": race.run["finished"], "status": race.run["status"],
        "temperature": temperature, "system_prompt": extra, "same_conditions": race.same, "warning": race.warning(),
        "models": [{"label": m["label"], "model": m["model"], "options": m["opts"], "conditions": race.cond(m), "score": race.rate(m)} for m in race.models],
        "suites": race.suites,
        "results": [{"model": m["label"], "suite": s["id"], "case": c["id"], **{k: r[k] for k in ("score", "reason", "output", "stats")}}
                    for m in race.models for s in race.suites for g in s["groups"] for c in g["cases"] if (r := race.by.get((m["id"], s["id"], c["id"])))],
    }, ensure_ascii=False, indent=1)


def as_csv(race):
    """One row per answer. Excel expects semicolons in Turkish and commas in English."""
    out = io.StringIO()
    w = csv.writer(out, delimiter=";" if lang.get() == "tr" else ",")

    def safe(v):  # a spreadsheet would run text like =HYPERLINK(...) as a formula
        return "'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" and v else v
    w.writerow(map(tr, ("Model", "Test", "Konu", "Soru", "Sonuç", "Puan", "Gerekçe", "Cevap", "Süre (sn)", "Token")))
    for s in race.suites:
        for g, c in engine.cases(s):
            for m in race.models:
                if r := race.by.get((m["id"], s["id"], c["id"])):
                    st, bpb = r["stats"], s.get("kind") == "bpb"
                    tokens = st["usage"]["in"] + st["usage"]["out"] if st.get("usage") else ""
                    score = "" if r["score"] is None else num(r["score"], 3) if bpb else f"{r['score']:g}"
                    w.writerow(map(safe, (m["label"], s["name"], g["name"], c["q"], "" if bpb else race.verdict(r), score,
                                          r["reason"], r["output"], num(st["total"], 2) if st.get("total") else "", tokens)))
    return "\ufeff" + out.getvalue()


def as_markdown(race):
    cell = lambda v: str(v).replace("|", "\\|").replace("\r", "").replace("\n", " ")
    row = lambda *v: "| " + " | ".join(map(cell, v)) + " |"
    _, extra = race.setup()
    out = [f"# {race.run['title']}", "", f"{race.date()}, Parkur" + (f". {tr('Herkes aynı koşulda')}." if race.same else ""), ""]
    if warning := race.warning():
        out += [f"> {warning}", ""]
    if extra:
        out += [f"{tr('Kendi system prompt’un')}:", "", *("> " + x for x in extra.splitlines()), ""]
    out += [row(tr("Konu"), *(m["label"] for m in race.models)), "|---|" + "---:|" * len(race.models), row(tr("Toplam puan"), *map(race.percent, race.models)),
            row(tr("Koşullar"), *(", ".join(race.tags(m)) for m in race.models))]
    out += [row(f"{s['name']}: {g['name']}", *(race.cell(m, s, g) for m in race.models)) for s in race.suites for g in s["groups"]]
    st = [race.stats(m) for m in race.models]
    out += [row(tr("Hız (token/sn)"), *(x["tps"] for x in st)), row(tr("Toplam token"), *(x["tokens"] for x in st)), row(tr("Maliyet"), *(x["cost"] for x in st))]
    return "\n".join(out) + "\n"


CSS = """*{box-sizing:border-box;margin:0}body{background:#F7F5F1;color:#161616;font:16px/1.55 Roboto,system-ui,-apple-system,"Segoe UI",sans-serif;padding:40px 20px 70px}main{max-width:1040px;margin:auto;display:grid;gap:30px}
h1{font-size:34px;letter-spacing:-.02em;line-height:1.15}h2{font-size:22px}h3{font-size:16px}.m{color:#4D4944}.box{background:#fff;border:1px solid #DDD7CE;border-radius:14px;overflow:auto}
table{border-collapse:collapse;width:100%}th,td{padding:9px 14px;border-bottom:1px solid #DDD7CE;text-align:right;font-variant-numeric:tabular-nums}th:first-child{text-align:left}tbody th{font-weight:400}tr:last-child>*{border-bottom:0}.s th{background:#EFEBE4;font-weight:600;text-align:left}.t>*{font-weight:700}
details{background:#fff;border:1px solid #DDD7CE;border-radius:12px;padding:12px 16px}details+details{margin-top:8px}summary{cursor:pointer;font-weight:600}summary:focus-visible{outline:3px solid #161616;outline-offset:3px}
.q{margin-top:16px;padding-top:14px;border-top:1px solid #DDD7CE}.q h3{white-space:pre-line;font-weight:500}.a{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr));gap:10px;margin-top:10px}.a>div{background:#F7F5F1;border-radius:9px;padding:10px 12px;font-size:14px}
pre{font:inherit;white-space:pre-wrap;overflow-wrap:anywhere;margin:6px 0}.ok{color:#0E5740}.no{color:#8C1D18}.w{border-left:3px solid #8C1D18;background:#fff;padding:10px 14px}.p{white-space:pre-wrap;background:#fff;border-left:3px solid #857D73;padding:10px 14px;margin-top:8px}
@media print{body{background:#fff;padding:0}.q{break-inside:avoid}}"""


def as_html(race):
    """A single file without scripts. Model answers are untrusted, so every value is escaped."""
    e = lambda v: html.escape(str(v))
    _, extra = race.setup()
    ranked = sorted(race.models, key=lambda m: -(race.rate(m) if race.rate(m) is not None else -1))
    stats = {m["id"]: race.stats(m) for m in ranked}
    head = "".join(f'<th scope="col">{e(m["label"])}</th>' for m in ranked)
    line = lambda name, f, cls="": f'<tr{cls}><th scope="row">{e(name)}</th>' + "".join(f"<td>{e(f(m))}</td>" for m in ranked) + "</tr>"
    body, detail = [line(tr("Toplam puan"), race.percent, ' class="t"'), line(tr("Koşullar"), lambda m: ", ".join(race.tags(m)))], []
    for s in race.suites:
        code = f' lang="{e(s["lang"])}"' if s.get("lang") else ""
        body.append(f'<tr class="s"><th scope="rowgroup" colspan="{len(ranked) + 1}"{code}>{e(s["name"])}</th></tr>')
        for g in s["groups"]:
            body.append(line(g["name"], lambda m, s=s, g=g: race.cell(m, s, g)))
            items = []
            for c in g["cases"]:
                answers = []
                for m in ranked:
                    if r := race.by.get((m["id"], s["id"], c["id"])):
                        mark = num(r["score"], 3) if s.get("kind") == "bpb" and r["score"] is not None else race.verdict(r)
                        answers.append(f'<div><b>{e(m["label"])}</b> <span class="{"ok" if r["score"] else "no"}">{e(mark)}</span><pre{code}>{e(r["output"])}</pre><span class="m">{e(r["reason"])}</span></div>')
                items.append(f'<div class="q"><h3{code}>{e(c["q"])}</h3><div class="a">{"".join(answers)}</div></div>')
            detail.append(f'<details><summary{code}>{e(s["name"])}: {e(g["name"])}</summary>{"".join(items)}</details>')
    body.append(f'<tr class="s"><th scope="rowgroup" colspan="{len(ranked) + 1}">{e(tr("Hız ve maliyet"))}</th></tr>')
    body += [line(tr("Hız (token/sn)"), lambda m: stats[m["id"]]["tps"]), line(tr("Toplam token"), lambda m: stats[m["id"]]["tokens"]), line(tr("Maliyet"), lambda m: stats[m["id"]]["cost"])]
    prompt = f'<section><h2>{e(tr("Kendi system prompt’un"))}</h2><p class="p">{e(extra)}</p></section>' if extra else ""
    same = f". {tr('Herkes aynı koşulda')}" if race.same else ""
    warning = f'<p class="w">{e(race.warning())}</p>' if race.warning() else ""
    small = tr("Soru sayısı az. Birkaç soruluk fark şans olabilir. Puanları kurallar verdi, yanılmış olabilirler.")
    few = max((sum(len(g["cases"]) for g in s["groups"]) for s in race.suites), default=0) < 50
    return f"""<!doctype html>
<html lang="{e(lang.get())}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>{e(race.run["title"])} | Parkur</title><style>{CSS}</style></head>
<body><main><header><h1>{e(race.run["title"])}</h1><p class="m">{e(race.date())}, Parkur{e(same)}</p></header>
{warning}<section class="box" tabindex="0" aria-label="{e(tr("Sonuç tablosu"))}"><table><thead><tr><th scope="col">{e(tr("Konu"))}</th>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></section>
{f'<p class="m">{e(small)}</p>' if few else ""}{prompt}<section><h2>{e(tr("Cevaplar"))}</h2><div style="margin-top:12px">{"".join(detail)}</div></section></main></body></html>
"""


FORMATS = {"html": as_html, "csv": as_csv, "json": as_json, "md": as_markdown}


def read_suite(text):
    """A suite someone else wrote: accept the documented format only."""
    def need(ok, message, *args):
        if not ok:
            raise ValueError(tr(message, *args))
    need(len(text) <= 2_000_000, "Dosya çok büyük.")
    try:
        d = json.loads(text.lstrip("\ufeff"))
    except json.JSONDecodeError:
        d = None
    need(isinstance(d, dict) and isinstance(d.get("groups"), list) and d["groups"] and str(d.get("name") or "").strip(), "Bu bir Parkur test seti dosyası değil.")
    is_num = lambda v: isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)
    groups, n = [], 0
    for g in d["groups"]:
        need(isinstance(g, dict) and isinstance(g.get("cases"), list), "Bu bir Parkur test seti dosyası değil.")
        cases = []
        for c in g["cases"]:
            n += 1
            k = c.get("check") if isinstance(c, dict) else None
            ok = isinstance(k, dict) and str(c.get("q") or "").strip() and k.get("type") in CHECKS and set(k) >= CHECKS[k["type"]]
            ok = ok and all(isinstance(k.get(f, []), list) and all(isinstance(x, str) and x for x in k.get(f, [])) for f in ("any", "none", "topic", "list", "keys"))
            ok = ok and all(k.get(f, ["x"]) for f in ("any", "none", "topic"))
            if ok and k["type"] == "json":
                ok = "list" in k or (isinstance(k.get("match"), dict) and "keys" in k and set(k["match"]) <= set(k["keys"]) and all(isinstance(v, str) for v in k["match"].values()))
            if ok and k["type"] == "number":
                ok = is_num(k["value"])
            if ok and k["type"] == "words":
                ok = is_num(k["min"]) and is_num(k["max"]) and 0 <= k["min"] <= k["max"]
            if ok and k["type"] in ("choice", "regex"):
                ok = isinstance(k["value"], str) and bool(k["value"])
            if ok and k["type"] == "injection":
                ok = isinstance(k["canary"], str) and bool(k["canary"])
            if ok and k["type"] == "regex":
                try:
                    ok = len(k["value"]) <= 500 and bool(re.compile(k["value"]))
                except re.error:
                    ok = False
            need(ok, "{0}. soru okunamadı, kuralını kontrol et.", n)
            cases.append({"id": f"soru-{n}", "q": str(c["q"]), "check": k})
        shots = [{"q": str(x["q"]), "a": str(x["a"])} for x in g.get("shots") or [] if isinstance(x, dict) and "q" in x and "a" in x]
        tokens = g.get("max_tokens")
        groups.append({"name": str(g.get("name") or "")[:80] or tr("Sorular"), "instruction": str(g.get("instruction") or ""),
                       "max_tokens": min(max(tokens, 8), 8192) if isinstance(tokens, int) and not isinstance(tokens, bool) else 400, **({"shots": shots} if shots else {}), "cases": cases})
    need(0 < n <= 500, "En fazla 500 soru eklenebilir.")
    return {"name": str(d["name"]).strip()[:60], "desc": str(d.get("desc") or "")[:200] or tr("Kendi setin, {0} soru.", n), "groups": groups,
            **({"lines": d["lines"]} if isinstance(d.get("lines"), str) else {})}
