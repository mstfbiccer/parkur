"""One client for every OpenAI-compatible provider."""
import asyncio
import ipaddress
import json
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import httpx

from . import store
from .i18n import tr

PRESETS = [
    {"id": "evren", "name": "EVREN", "base_url": "https://evren-llmapi.ssyz.org.tr/v1", "keys": "https://evren.ssyz.org.tr/api-keys"},
    {"id": "openai", "name": "OpenAI", "base_url": "https://api.openai.com/v1", "keys": "https://platform.openai.com/api-keys"},
    {"id": "anthropic", "name": "Anthropic", "base_url": "https://api.anthropic.com/v1", "keys": "https://console.anthropic.com/settings/keys"},
    {"id": "gemini", "name": "Google Gemini", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "keys": "https://aistudio.google.com/apikey"},
    {"id": "openrouter", "name": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "keys": "https://openrouter.ai/settings/keys"},
    {"id": "xai", "name": "xAI", "base_url": "https://api.x.ai/v1", "keys": "https://console.x.ai"},
    {"id": "mistral", "name": "Mistral", "base_url": "https://api.mistral.ai/v1", "keys": "https://console.mistral.ai/api-keys"},
    {"id": "deepseek", "name": "DeepSeek", "base_url": "https://api.deepseek.com/v1", "keys": "https://platform.deepseek.com/api_keys"},
    {"id": "qwen", "name": "Alibaba Qwen", "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "keys": "https://modelstudio.console.alibabacloud.com"},
    {"id": "moonshot", "name": "Moonshot Kimi", "base_url": "https://api.moonshot.ai/v1", "keys": "https://platform.moonshot.ai/console/api-keys"},
    {"id": "zai", "name": "Z.ai GLM", "base_url": "https://api.z.ai/api/paas/v4", "keys": "https://z.ai/manage-apikey/apikey-list"},
    {"id": "minimax", "name": "MiniMax", "base_url": "https://api.minimax.io/v1", "keys": "https://platform.minimax.io"},
    {"id": "cohere", "name": "Cohere", "base_url": "https://api.cohere.ai/compatibility/v1", "keys": "https://dashboard.cohere.com/api-keys"},
    {"id": "perplexity", "name": "Perplexity", "base_url": "https://api.perplexity.ai/v1", "keys": "https://www.perplexity.ai/settings/api"},
    {"id": "groq", "name": "Groq", "base_url": "https://api.groq.com/openai/v1", "keys": "https://console.groq.com/keys"},
    {"id": "cerebras", "name": "Cerebras", "base_url": "https://api.cerebras.ai/v1", "keys": "https://cloud.cerebras.ai"},
    {"id": "sambanova", "name": "SambaNova", "base_url": "https://api.sambanova.ai/v1", "keys": "https://cloud.sambanova.ai"},
    {"id": "together", "name": "Together AI", "base_url": "https://api.together.xyz/v1", "keys": "https://api.together.ai/settings/api-keys"},
    {"id": "fireworks", "name": "Fireworks AI", "base_url": "https://api.fireworks.ai/inference/v1", "keys": "https://app.fireworks.ai"},
    {"id": "huggingface", "name": "Hugging Face", "base_url": "https://router.huggingface.co/v1", "keys": "https://huggingface.co/settings/tokens"},
    {"id": "nvidia", "name": "NVIDIA NIM", "base_url": "https://integrate.api.nvidia.com/v1", "keys": "https://build.nvidia.com"},
    {"id": "deepinfra", "name": "DeepInfra", "base_url": "https://api.deepinfra.com/v1/openai", "keys": "https://deepinfra.com/dash/api_keys"},
    {"id": "nebius", "name": "Nebius", "base_url": "https://api.tokenfactory.nebius.com/v1", "keys": "https://tokenfactory.nebius.com"},
    {"id": "novita", "name": "Novita AI", "base_url": "https://api.novita.ai/openai/v1", "keys": "https://novita.ai/settings/key-management"},
    {"id": "hyperbolic", "name": "Hyperbolic", "base_url": "https://api.hyperbolic.xyz/v1", "keys": "https://app.hyperbolic.xyz"},
    {"id": "vercel", "name": "Vercel AI Gateway", "base_url": "https://ai-gateway.vercel.sh/v1", "keys": "https://vercel.com/ai-gateway"},
]
# programs that serve models on this computer, with their default ports
LOCAL = [
    {"id": "ollama", "name": "Ollama", "base_url": "http://localhost:11434/v1", "keys": "", "local": True},
    {"id": "lmstudio", "name": "LM Studio", "base_url": "http://localhost:1234/v1", "keys": "", "local": True},
    {"id": "vllm", "name": "vLLM", "base_url": "http://localhost:8000/v1", "keys": "", "local": True},
    {"id": "llamacpp", "name": "llama.cpp / MLX", "base_url": "http://localhost:8080/v1", "keys": "", "local": True},
    {"id": "jan", "name": "Jan", "base_url": "http://localhost:1337/v1", "keys": "", "local": True},
    {"id": "koboldcpp", "name": "KoboldCpp", "base_url": "http://localhost:5001/v1", "keys": "", "local": True},
]
LOCAL_IDS = {p["id"] for p in LOCAL}
NOT_CHAT = ("embed", "rerank", "-asr", "whisper", "tts", "voxcpm", "-ocr", "ocr-", "guard", "moderation", "dall-e", "image", "laya", "clef", "realtime", "transcribe")

client = httpx.AsyncClient(timeout=httpx.Timeout(600, connect=15))
_dropped = {}    # (provider, model) -> optional parameters that model refuses
_prices = {}     # (provider, model) -> price info
_slots = {}      # provider or (provider, model) -> semaphore


class ProviderError(Exception):
    pass


TAILNET = ipaddress.ip_network("100.64.0.0/10")


def check_url(url, has_key=True):
    """Plain http is fine on your own network; a key must never cross the internet unencrypted."""
    url = url.strip().rstrip("/")
    if "://" not in url:
        url = "http://" + url
    url = re.sub(r"/(chat/completions|models)$", "", url)
    u = urlparse(url)
    host = u.hostname or ""
    if u.scheme not in ("http", "https") or not host or u.username:
        raise ValueError(tr("Adres http:// ya da https:// ile başlamalı."))
    try:
        ip = ipaddress.ip_address(host)
        near = ip.is_private or ip.is_loopback or (ip.version == 4 and ip in TAILNET)
    except ValueError:
        near = "." not in host or host.endswith((".local", ".lan", ".home.arpa", ".internal", ".ts.net"))
    if u.scheme == "http" and not near and has_key:
        raise ValueError(tr("Bu adres internet üzerinden ve şifresiz. Anahtarın açıkta gitmemesi için https kullan."))
    return url + "/v1" if not u.path else url


async def find_local():
    """Which local model servers are running right now?"""
    async def look(p):
        try:
            r = await client.get(p["base_url"] + "/models", timeout=1.5)
            n = len(r.json().get("data") or []) if r.status_code == 200 else None
            return p | {"count": n} if n is not None or r.status_code == 401 else None
        except (httpx.HTTPError, ValueError, AttributeError):
            return None
    return [p for p in await asyncio.gather(*map(look, LOCAL)) if p]


def provider(pid):
    p = store.one("SELECT * FROM providers WHERE id=?", pid)
    if not p:
        raise ProviderError(tr("Bu provider kaldırılmış."))
    return p


def _headers(pid, key=None):
    key = store.get_key(pid) if key is None else key
    h = {"Content-Type": "application/json"}
    if key:
        h["Authorization"] = f"Bearer {key}"
        if pid == "anthropic":
            h |= {"x-api-key": key, "anthropic-version": "2023-06-01"}
    return h


def _explain(status, raw):
    try:
        d = json.loads(raw)
        d = d[0] if isinstance(d, list) else d
        e = d.get("error", d)
        msg = e.get("message", "") if isinstance(e, dict) else str(e)
    except (ValueError, AttributeError, IndexError):
        msg = ""
    lead = {401: tr("Anahtar geçersiz ya da süresi dolmuş"), 402: tr("Kredi yetersiz"), 403: tr("Bu işlem için izin yok"),
            404: tr("Model ya da adres bulunamadı"), 429: tr("Rate limit’e takıldı"), 503: tr("Model şu an dolu")}.get(status) or tr("Hata {0}", status)
    return f"{lead}. {msg[:240]}".strip()


async def list_models(pid, base_url=None, key=None):
    base = base_url or provider(pid)["base_url"]
    try:
        r = await client.get(f"{base}/models", headers=_headers(pid, key), timeout=25)
    except httpx.HTTPError:
        raise ProviderError(tr("Adrese ulaşılamadı. Kendi bilgisayarın ya da sunucunsa model programının açık olduğundan ve adresin doğru olduğundan emin ol."))
    if r.status_code != 200:
        raise ProviderError(_explain(r.status_code, r.content))
    try:
        data = r.json()
    except ValueError:
        raise ProviderError(_explain(r.status_code, r.content))
    items = data.get("data", data.get("models", [])) if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ProviderError(_explain(r.status_code, r.content))
    out = []
    for m in items:
        if not isinstance(m, dict):
            continue
        mid = (m.get("id") or m.get("name") or "").removeprefix("models/")
        if not mid:
            continue
        pr = m.get("pricing") or {}
        price = None
        try:
            if pr.get("prompt_token_price") is not None:
                price = {"in": float(pr["prompt_token_price"]), "out": float(pr["completion_token_price"]), "cur": pr.get("currency", ""), "peak": pr.get("peak")}
            elif pr.get("prompt") is not None:
                price = {"in": float(pr["prompt"]), "out": float(pr["completion"]), "cur": "$"}
        except (TypeError, ValueError, KeyError):
            price = None
        _prices[(pid, mid)] = price
        out.append({"id": mid, "price": price, "chat": m.get("task", "chat") == "chat" and not any(x in mid.lower() for x in NOT_CHAT)})
    return sorted(out, key=lambda x: (not x["chat"], x["id"].lower()))


def _cost(pid, model, usage):
    p = _prices.get((pid, model))
    if not p or p["in"] < 0 or p["out"] < 0:
        return None
    c = p["in"] * usage.get("in", 0) + p["out"] * usage.get("out", 0)
    peak = p.get("peak") or {}
    if peak.get("multiplier"):
        now = datetime.now(timezone(timedelta(hours=3)))
        if now.isoweekday() in peak.get("days", []) and peak.get("start", "99") <= f"{now:%H:%M}" < peak.get("end", "00"):
            c *= float(peak["multiplier"])
    return {"value": c, "cur": p["cur"]}


async def prime_prices(pids):
    for pid in pids:
        if not any(k[0] == pid for k in _prices):
            try:
                await list_models(pid)
            except Exception:
                pass  # prices are a nicety


def _body(pid, model, messages, max_tokens, temperature, thinking):
    b = {"model": model, "messages": messages, "stream": True, "max_tokens": max_tokens,
         "temperature": temperature, "stream_options": {"include_usage": True}}
    if pid == "evren":
        b["thinking"] = thinking
    for k in _dropped.get((pid, model), ()):
        if k == "max_tokens":
            b["max_completion_tokens"] = b.pop("max_tokens")
        else:
            b.pop(k, None)
    return b


async def stream(pid, model, messages, *, max_tokens=1024, temperature=0.0, thinking=False):
    """Yield ("text", s), ("reasoning", s) and finally ("stats", {...})."""
    base, tries = provider(pid)["base_url"], 0
    if thinking:
        max_tokens = max(max_tokens, 4096)
    while True:
        body = _body(pid, model, messages, max_tokens, temperature, thinking)
        t0, first, n, usage, finish = time.perf_counter(), None, 0, None, None
        wait = 0.0
        try:
            async with client.stream("POST", f"{base}/chat/completions", json=body, headers=_headers(pid)) as r:
                if r.status_code != 200:
                    raw = (await r.aread()).decode("utf-8", "replace")
                    tries += 1
                    if r.status_code in (400, 422) and tries < 6:
                        low = raw.lower()
                        bad = next((k for k in ("stream_options", "thinking", "temperature", "max_tokens")
                                    if k in body and (k in low or (k == "stream_options" and "include_usage" in low))), None)
                        if bad:
                            _dropped.setdefault((pid, model), set()).add(bad)
                            continue
                    if r.status_code in (429, 502, 503, 529) and tries < 6:
                        try:
                            wait = min(30.0, float(r.headers.get("retry-after", "")))
                        except ValueError:
                            wait = min(30.0, 1.5 * 2 ** tries)
                    else:
                        raise ProviderError(_explain(r.status_code, raw))
                else:
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if not data:
                            continue
                        if data == "[DONE]":
                            break
                        try:
                            ev = json.loads(data)
                        except ValueError:
                            raise ProviderError(_explain(500, data))
                        if not isinstance(ev, dict):
                            continue
                        if ev.get("error"):
                            raise ProviderError(_explain(500, data))
                        u = ev.get("usage")
                        if u:
                            usage = {"in": u.get("prompt_tokens") or 0, "out": u.get("completion_tokens") or 0}
                        for ch in ev.get("choices") or []:
                            finish = ch.get("finish_reason") or finish
                            d = ch.get("delta") or {}
                            th = d.get("reasoning_content") or d.get("reasoning")
                            for kind, s in (("reasoning", th), ("text", d.get("content"))):
                                if isinstance(s, str) and s:
                                    first = first or time.perf_counter()
                                    n += len(s)
                                    yield kind, s
                    end = time.perf_counter()
                    exact = usage is not None
                    usage = usage or {"in": sum(len(str(m["content"])) for m in messages) // 3, "out": n // 3}
                    gen = max(end - (first or end), 1e-3)
                    yield "stats", {"ttft": round((first or end) - t0, 2), "total": round(end - t0, 2), "usage": usage, "exact": exact,
                                    "tps": round(usage["out"] / gen, 1) if gen > 0.05 else None,
                                    "cost": _cost(pid, model, usage), "finish": finish,
                                    "temperature": body.get("temperature")}
                    return
        except httpx.HTTPError as e:
            if first or tries >= 3:
                raise ProviderError(tr("Bağlantı koptu ({0}).", type(e).__name__))
            tries += 1
            wait = 2.0
        await asyncio.sleep(wait)


async def ask(pid, model, messages, **kw):
    # the model slot comes first, so models of one provider take turns instead of queueing behind each other
    async with _slots.setdefault((pid, model), asyncio.Semaphore(2)), _slots.setdefault(pid, asyncio.Semaphore(2 if pid in LOCAL_IDS else 8)):
        text, stats = "", {}
        async for kind, v in stream(pid, model, messages, **kw):
            if kind == "text":
                text += v
            elif kind == "stats":
                stats = v
        return text, stats
