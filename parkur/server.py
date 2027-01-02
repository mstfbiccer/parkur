"""Parkur: a local race track for language models. Binds to this computer only."""
import asyncio
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

import httpx
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import colab, engine, export, providers, store, tokens
from .i18n import DICTS, lang, tr

PORT = int(os.getenv("PARKUR_PORT", "8350"))
WEB = Path(__file__).parent / "web"
desktop = []  # the native window, when there is one
PRESET = {p["id"]: p for p in providers.PRESETS + providers.LOCAL}


@asynccontextmanager
async def life(app):
    store.sweep()
    if not store.one("SELECT 1 FROM providers") and store.get_key("evren"):
        p = PRESET["evren"]  # key already on this computer
        store.run("INSERT INTO providers VALUES(?,?,?,?)", p["id"], p["name"], p["base_url"], time.time())
    yield
    await providers.client.aclose()

app = FastAPI(lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(req: Request, nxt):
    code = req.headers.get("x-lang", "")
    if code in DICTS:
        lang.set(code)
    hosts = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
    origin = req.headers.get("origin")
    if req.headers.get("host") not in hosts or (origin and origin not in {f"http://{h}" for h in hosts}):
        return JSONResponse({"error": tr("Bu adresten erişilemez.")}, 403)
    if req.method != "GET" and not req.headers.get("content-type", "").startswith("application/json"):
        return JSONResponse({"error": tr("Geçersiz istek.")}, 415)
    r = await nxt(req)
    r.headers["Content-Security-Policy"] = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; "
                                            "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Cache-Control"] = "no-cache"
    return r


@app.exception_handler(ValueError)
@app.exception_handler(providers.ProviderError)
@app.exception_handler(colab.ColabError)
@app.exception_handler(tokens.TokenError)
async def known(_, e):
    return JSONResponse({"error": str(e)}, 400)


def models():
    return [m | {"opts": json.loads(m["opts"])} for m in store.q("SELECT * FROM models ORDER BY created")]


@app.get("/api/languages")
async def languages():
    return dict(sorted(((k, d["_name"]) for k, d in DICTS.items()), key=lambda x: (x[0] not in ("tr", "en"), x[0] != "tr", x[0])))


@app.get("/api/state")
async def state():
    light = [{"id": s["id"], "name": s["name"], "desc": s["desc"], "own": s.get("own", False), "lang": s.get("lang"), "lines": s.get("lines"), "kind": s.get("kind"), "groups": [
        {"name": g["name"], "instruction": g.get("instruction", ""), "cases": [c["q"] for c in g["cases"]]} for g in s["groups"]]} for s in engine.suites()]
    return {"providers": store.q("SELECT id,name,base_url FROM providers ORDER BY created"), "presets": providers.PRESETS,
            "models": models(), "suites": light, "runs": runs(), "chats": store.q("SELECT id,title,updated FROM chats ORDER BY updated DESC LIMIT 60")}


# ---------- providers and models

@app.post("/api/providers")
async def add_provider(b: dict):
    key = str(b.get("key") or "").strip()
    pid = b.get("id")
    if pid in PRESET:
        name, url = PRESET[pid]["name"], PRESET[pid]["base_url"]  # never let a caller redirect a preset's key
    else:
        name, url = str(b.get("name") or "").strip()[:40], providers.check_url(str(b.get("base_url") or ""), bool(key))
        name = name or urlparse(url).hostname
        pid = "c" + uuid.uuid4().hex[:8]
    cloud = pid in PRESET and not PRESET[pid].get("local")
    if cloud and not key and not store.get_key(pid):
        raise ValueError(tr("Bu provider için API anahtarı gerekli."))
    found = await providers.list_models(pid, url, key or None)
    unchecked = False
    if cloud:
        try:  # some providers list models for anyone, so success says nothing about the key
            await providers.list_models(pid, url, "")
            unchecked = True
        except providers.ProviderError:
            pass
    if key:
        store.set_key(pid, key)
    store.run("INSERT OR REPLACE INTO providers VALUES(?,?,?,?)", pid, name, url, time.time())
    return {"id": pid, "name": name, "models": found, "unchecked": unchecked}


@app.get("/api/local")
async def local():
    return await providers.find_local()


@app.delete("/api/providers/{pid}")
async def del_provider(pid: str):
    store.run("DELETE FROM providers WHERE id=?", pid)
    store.run("DELETE FROM models WHERE provider_id=?", pid)
    store.del_key(pid)
    return {}


@app.get("/api/providers/{pid}/models")
async def provider_models(pid: str):
    return await providers.list_models(pid)


@app.post("/api/models")
async def add_model(b: dict):
    pid, name = str(b["provider_id"]), str(b["model"]).strip()[:200]
    o = b.get("opts") or {}
    if pid == "colab":
        if not colab.REPO.fullmatch(name):
            raise ValueError(tr("Model adı kullanıcı/model biçiminde olmalı, örneğin BILGEM-AI/Bilge-9B-base."))
        rep = float(o.get("rep") or 1)
        if not 1 <= rep <= 2:
            raise ValueError(tr("Repetition penalty 1 ile 2 arasında olmalı."))
        opts = {"repo": name, "quant": "none" if o.get("quant") == "none" else "4bit", "rep": rep, "base": bool(o.get("base"))}
        label = name.split("/")[1] + (" (tam)" if opts["quant"] == "none" else "") + (f" rp{rep:g}" if rep != 1 else "")
    else:
        providers.provider(pid)
        opts = {"thinking": bool(o.get("thinking"))}
        label = name.split("/")[-1] + (" (düşünen)" if opts["thinking"] else "")
    js = json.dumps(opts, sort_keys=True)
    if store.one("SELECT 1 FROM models WHERE provider_id=? AND model=? AND opts=?", pid, name, js):
        raise ValueError(tr("Bu model zaten kadroda."))
    used = [m["color"] for m in store.q("SELECT color FROM models")]
    color = min(range(8), key=lambda i: (used.count(i), i))
    mid = uuid.uuid4().hex[:10]
    store.run("INSERT INTO models VALUES(?,?,?,?,?,?,?)", mid, pid, name, label, color, js, time.time())
    return {"id": mid}


@app.delete("/api/models/{mid}")
async def del_model(mid: str):
    store.run("DELETE FROM models WHERE id=?", mid)
    return {}


# ---------- colab

@app.get("/api/colab")
async def colab_state():
    return {"installed": bool(colab.cli()), "mac": sys.platform == "darwin", **colab.state}


@app.post("/api/colab/login")
async def colab_login():
    exe = colab.cli()
    if not exe or sys.platform != "darwin":
        raise ValueError(tr("Terminalde 'colab sessions' yazıp giriş yap."))
    if not re.fullmatch(r"[\w./ -]+", exe):
        raise ValueError(tr("Colab aracının yolu beklenmedik."))
    subprocess.Popen(["osascript", "-e", f'tell application "Terminal" to do script "\'{exe}\' sessions"', "-e", 'tell application "Terminal" to activate'])
    return {}


@app.post("/api/colab/start")
async def colab_start(b: dict):
    await colab.start(str(b.get("gpu", "T4")))
    return colab.state


@app.post("/api/colab/stop")
async def colab_stop(b: dict):
    await colab.stop()
    return colab.state


# ---------- chat

@app.post("/api/chat")
async def chat(b: dict):
    m = store.one("SELECT * FROM models WHERE id=?", str(b["model_id"]))
    if not m:
        raise ValueError(tr("Model kadroda yok."))
    msgs = [{"role": x["role"], "content": str(x["content"])} for x in b["messages"] if x["role"] in ("system", "user", "assistant")]
    opts = json.loads(m["opts"])

    async def out():
        line = lambda k, v: json.dumps({k: v}, ensure_ascii=False) + "\n"
        try:
            if m["provider_id"] == "colab":
                got = []
                plain = "\n\n".join((engine.labels(lang.get())[x["role"] != "user"] + " ") + x["content"] for x in msgs) + "\n\n" + engine.labels(lang.get())[1]
                one = len(msgs) == 1
                await colab.job(opts, [{"id": "x", "messages": None if opts.get("base") else msgs, "prompt": msgs[0]["content"] if one else plain,
                                        "max_tokens": 512, "stop": None if one or not opts.get("base") else ["\n" + engine.labels(lang.get())[0]]}], got.append)
                r = got[-1] if got else {"error": tr("Cevap gelmedi.")}
                if r.get("error"):
                    raise colab.ColabError(r["error"])
                yield line("text", r["text"])
                yield line("stats", {"total": r["seconds"], "tps": round(r["tout"] / max(r["seconds"], .01), 1), "usage": {"in": r["tin"], "out": r["tout"]}})
            else:
                await providers.prime_prices([m["provider_id"]])
                async for k, v in providers.stream(m["provider_id"], m["model"], msgs, max_tokens=8192, temperature=0.6, thinking=bool(b.get("thinking") or opts.get("thinking"))):
                    yield line(k, v)
        except (providers.ProviderError, colab.ColabError) as e:
            yield line("error", str(e))
        except Exception as e:
            yield line("error", tr("Beklenmeyen hata: {0}", type(e).__name__))
    return StreamingResponse(out(), media_type="application/x-ndjson")


@app.put("/api/chats/{cid}")
async def save_chat(cid: str, b: dict):
    store.run("INSERT OR REPLACE INTO chats VALUES(?,?,?,?)", cid[:40], str(b["title"])[:80], json.dumps(b["body"], ensure_ascii=False), time.time())
    return {}


@app.get("/api/chats/{cid}")
async def get_chat(cid: str):
    r = store.one("SELECT * FROM chats WHERE id=?", cid)
    if not r:
        raise ValueError(tr("Sohbet bulunamadı."))
    return json.loads(r["body"])


@app.delete("/api/chats/{cid}")
async def del_chat(cid: str):
    store.run("DELETE FROM chats WHERE id=?", cid)
    return {}


# ---------- tests

def runs():
    out = []
    for r in store.q("SELECT id,title,status,created,config FROM runs ORDER BY created DESC LIMIT 60"):
        cfg = json.loads(r.pop("config"))
        out.append(r | {"models": [{"label": m["label"], "color": m["color"]} for m in cfg["models"]]})
    return out


@app.post("/api/runs")
async def new_run(b: dict):
    return {"id": engine.start(b.get("models", []), b.get("suites", []), b.get("temperature", 0), b.get("extra", ""), bool(b.get("same")))}


@app.get("/api/runs/{rid}")
async def get_run(rid: str, after: int = 0):
    store.sweep()
    r = store.one("SELECT * FROM runs WHERE id=?", rid)
    if not r:
        raise ValueError(tr("Bu koşu silinmiş."))
    res = store.q("SELECT id,model_id,suite_id,case_id,score,output,reason,stats FROM results WHERE run_id=? AND id>? ORDER BY id", rid, after)
    for x in res:
        x["stats"] = json.loads(x["stats"])
    if r["note"] == "closed":
        r["note"] = tr("Uygulama kapandığı için yarım kaldı.")
    race = export.Race(r | {"config": json.loads(r["config"])}, [])  # conditions can change while the race runs, so every poll gets them
    return r | {"config": None if after else race.cfg, "results": res, "colab": colab.state["busy"],
                "conditions": {m["id"]: race.tags(m) for m in race.models}, "warning": race.warning()}


@app.post("/api/runs/{rid}/stop")
async def stop_run(rid: str, b: dict):
    engine.stop(rid)
    return {}


@app.post("/api/results/{i}")
async def override(i: int, b: dict):
    store.run("UPDATE results SET score=?, reason=? WHERE id=?", 1.0 if b.get("ok") else 0.0, tr("Elle işaretlendi"), i)
    return {}


@app.get("/api/mcp")
async def mcp_command():
    """How an AI assistant starts our MCP server on this computer."""
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):
        console = exe.with_name("parkur-mcp.exe")  # on Windows only a console program can talk over stdio
        return {"command": str(console if console.exists() else exe), "args": ["--mcp"], "windows": os.name == "nt"}
    return {"command": str(exe), "args": ["-m", "parkur.server", "--mcp"], "windows": os.name == "nt"}


@app.delete("/api/runs/{rid}")
async def del_run(rid: str):
    engine.stop(rid)
    store.run("DELETE FROM runs WHERE id=?", rid)
    return {}


@app.post("/api/suites")
async def add_suite(b: dict):
    return {"id": engine.own_suite(str(b.get("name", "")), str(b.get("instruction", "")), str(b.get("lines", "")), b.get("id"))["id"]}


async def hand_over(name, text):
    """In the desktop window ask where to save; in a browser let the page download it."""
    if not desktop:
        return {"name": name, "text": text}
    import webview
    ext = name.rpartition(".")[2]
    picked = await asyncio.to_thread(desktop[0].create_file_dialog, webview.FileDialog.SAVE, "", False, name)
    if not picked:
        return {"cancelled": True}
    path = Path(picked if isinstance(picked, str) else picked[0])
    if path.suffix.lower() != "." + ext:
        path = path.with_name(path.name + "." + ext)
    try:
        path.write_text(text, "utf-8", newline="")
    except OSError:
        raise ValueError(tr("Dosya kaydedilemedi. Başka bir klasör dene.")) from None
    return {"saved": path.name}


def load_race(rid):
    r = store.one("SELECT * FROM runs WHERE id=?", rid)
    if not r:
        raise ValueError(tr("Bu koşu silinmiş."))
    res = [x | {"stats": json.loads(x["stats"])} for x in store.q("SELECT * FROM results WHERE run_id=? ORDER BY id", rid)]
    return export.Race(r | {"config": json.loads(r["config"])}, res)


@app.post("/api/runs/{rid}/export")
async def export_run(rid: str, b: dict):
    race, kind = load_race(rid), str(b.get("format"))
    if kind not in export.FORMATS:
        raise ValueError(tr("Geçersiz istek."))
    return await hand_over(export.filename(race.run["title"], kind), export.FORMATS[kind](race))


@app.post("/api/runs/{rid}/copy")
async def copy_run(rid: str, b: dict):
    return {"text": export.as_markdown(load_race(rid))}


@app.post("/api/suites/{sid}/export")
async def export_suite(sid: str, b: dict):
    s = engine.suite(sid)
    if not s:
        raise ValueError(tr("Bu set silinmiş."))
    return await hand_over(export.filename(s["name"], "json"), json.dumps({k: v for k, v in s.items() if k != "own"}, ensure_ascii=False, indent=1))


@app.post("/api/suites/import")
async def import_suite(b: dict):
    s = engine.import_suite(str(b.get("text", "")))
    return {"id": s["id"], "name": s["name"]}


@app.delete("/api/suites/{sid}")
async def del_suite(sid: str):
    store.run("DELETE FROM suites WHERE id=?", sid)
    return {}


@app.post("/api/tokenize")
async def tokenize(b: dict):
    text = str(b.get("text", ""))[:20000]
    if not text.strip():
        raise ValueError(tr("Bir metin yaz."))
    if b.get("repo"):
        return await tokens.split(str(b["repo"]).strip(), text)
    m = store.one("SELECT * FROM models WHERE id=?", str(b.get("model_id")))
    if not m:
        raise ValueError(tr("Model kadroda yok."))
    if m["provider_id"] == "colab":
        return await tokens.split(m["model"], text)
    return await tokens.count_api(m["provider_id"], m["model"], text)


@app.get("/")
async def index():
    return FileResponse(WEB / "index.html")

app.mount("/", StaticFiles(directory=WEB))


def _running():
    try:
        return "Parkur" in httpx.get(f"http://localhost:{PORT}/", timeout=2).text
    except httpx.HTTPError:
        return False


def main():
    """`parkur` opens a desktop window, `--web` the browser, `--server` neither, `--mcp` talks to an AI assistant,
    `list` and `race` work in the terminal."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:  # a Windows program without a console has neither
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115
    if "--mcp" in sys.argv[1:]:
        from .mcp_server import serve
        return serve()
    if sys.argv[1:] and sys.argv[1] in ("list", "race", "compare", "rescore", "-h", "--help"):
        from .cli import main as cli
        sys.exit(cli(sys.argv[1:]))
    url, mode = f"http://localhost:{PORT}", next((a for a in sys.argv[1:] if a in ("--web", "--server")), "")
    server = thread = None
    if not _running():
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        while thread.is_alive() and not server.started:
            time.sleep(.05)
        if not server.started:
            sys.exit(tr("{0} numaralı port başka bir program tarafından kullanılıyor. PARKUR_PORT ile değiştirebilirsin.", PORT))
    if not mode:
        try:
            import webview
            webview.settings["ALLOW_DOWNLOADS"] = True
            desktop.append(webview.create_window("Parkur", url, width=1240, height=820, min_size=(420, 560), background_color="#F7F5F1", text_select=True))
            webview.start(private_mode=False, storage_path=str(store.HOME / "window"))
            if server:
                server.should_exit = True
                thread.join(4)
            return
        except Exception as e:  # e.g. Linux without a web view library
            print(tr("Pencere açılamadı ({0}), tarayıcıda açılıyor.", type(e).__name__), file=sys.stderr)
            desktop.clear()
    if mode != "--server":
        webbrowser.open(url)
    try:
        while thread and thread.is_alive():
            thread.join(1)
    except KeyboardInterrupt:
        server.should_exit = True
        thread.join(4)


if __name__ == "__main__":
    main()
