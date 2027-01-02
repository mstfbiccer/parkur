"""Accessibility audit: axe-core on every screen in every language, plus keyboard and reflow checks.

    npm pack axe-core && tar xzf axe-core-*.tgz
    uv run --with playwright playwright install chromium
    uv run --with playwright python tests/a11y.py package/axe.min.js
"""
import json
import os
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ |= {"PARKUR_HOME": tempfile.mkdtemp(), "PARKUR_KEYS": "file", "PARKUR_PORT": "8399"}
sys.path.insert(0, str(Path(__file__).parent.parent))

import httpx
import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse, StreamingResponse
from playwright.sync_api import sync_playwright

from parkur.server import app

AXE = Path(sys.argv[1]).read_text("utf-8")
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]
URL = "http://localhost:8399/"
fake, problems, checked = FastAPI(), [], 0


@fake.get("/v1/models")
def models():
    return {"data": [{"id": "model-a", "pricing": {"prompt": "0.000001", "completion": "0.000002"}}, {"id": "model-b"}]}


@fake.post("/v1/chat/completions")
async def chat(b: dict):
    if b["model"] == "model-a" and "temperature" in b:  # like Claude 4.7 and later
        return JSONResponse({"error": {"message": "temperature is not supported"}}, 400)
    text = "# Title\n\nShort **answer** with `code`.\n\n```\nkill 42\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |" if len(b["messages"]) == 1 else ("B" if b["model"] == "model-a" else "Answer: 35")
    return StreamingResponse((f"data: {json.dumps(x)}\n\n" for x in (
        {"choices": [{"delta": {"reasoning": "Thinking"}}]}, {"choices": [{"delta": {"content": text}}]}, {"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 9}})), media_type="text/event-stream")


def serve(target, port):
    s = uvicorn.Server(uvicorn.Config(target, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=s.run, daemon=True).start()
    while not s.started:
        time.sleep(.05)


def ok(condition, what):
    global checked
    checked += 1
    if not condition:
        problems.append(what)


def audit(page, name):
    page.wait_for_timeout(700)
    page.evaluate(AXE)
    r = page.evaluate("tags => axe.run(document, {runOnly: {type: 'tag', values: tags}, rules: {'color-contrast-enhanced': {enabled: true}}})", TAGS)
    ok(len(r["passes"]) > 10, f"{name}: axe did not run")
    for v in r["violations"]:
        for n in v["nodes"][:3]:
            problems.append(f"{name}: {v['id']} ({v['impact']}) {n['target']} {n['failureSummary'].splitlines()[-1].strip()}")
    text = page.inner_text("body")
    ok(not any(x in text for x in ("[object", "undefined", "NaN", "{0}")), f"{name}: broken text on the page")
    wide = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    ok(wide <= 0, f"{name}: page scrolls sideways by {wide}px")


def focus(page):
    return page.evaluate("(document.activeElement.getAttribute('aria-label') || document.activeElement.textContent || document.activeElement.tagName).trim()")


def tab_to(page, text, limit=80):
    for _ in range(limit):
        page.keyboard.press("Tab")
        if text in focus(page):
            return True
    return False


def screens(page, lang, width):
    w = {"tr": ("Yarışı başlat", "bitti", "Gönder", "Modeller", "Dışa aktar", "Asistana bağla"), "en": ("Start the race", "Finished", "Send", "Models", "Export", "Connect an assistant")}[lang]
    tag = f"{lang} {width}px"

    def visit(h):
        page.goto(URL + "#" + h)
        page.wait_for_selector("#page h1", state="attached")
        ok(page.title().endswith("| Parkur") and len(page.title()) > 9, f"{tag} {h}: page title")
        ok(page.get_attribute("html", "lang") == lang, f"{tag}: language of page")
    visit("sohbet")
    audit(page, f"{tag} chat, empty")
    page.fill("textarea", "hi")
    page.keyboard.press("Enter")
    page.wait_for_selector(".ans footer button")
    audit(page, f"{tag} chat, answered")
    visit("yaris")
    page.click(".suite button[aria-expanded]")
    audit(page, f"{tag} race, setup")
    page.click(f"text={w[0]}")
    page.wait_for_selector(f"text={w[1]}", timeout=30000)
    page.click(".grp button")
    ok(page.locator(".warn").count() == 1 and page.locator(".tags li").count() >= 4, f"{tag}: conditions and warning on the race page")
    ok(page.locator('.tags', has_text=re.compile('Varsayılan temperature|Default temperature')).count() == 1 and "decoding" in page.inner_text(".warn"), f"{tag}: a refused temperature shows up while the race runs")
    audit(page, f"{tag} race, results")
    page.click(f"text={w[4]}")
    page.wait_for_selector("dialog .tile")
    audit(page, f"{tag} export dialog")
    with page.expect_download() as d:
        page.click("dialog .tile")
    page.wait_for_timeout(500)
    d.value.save_as(report := Path(tempfile.mkdtemp()) / "report.html")
    ok(page.locator("dialog").count() == 0, f"{tag}: export dialog closes")
    page.goto(report.as_uri())
    page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
    audit(page, f"{tag} exported report")
    visit("tokenizer")
    audit(page, f"{tag} tokenizer")
    visit("modeller")
    page.wait_for_selector(".list button")
    audit(page, f"{tag} models")
    page.click(f"text={w[5]}")
    page.wait_for_selector("dialog .snip")
    audit(page, f"{tag} assistant dialog")
    page.keyboard.press("Escape")
    page.click(".pad > .row button")
    audit(page, f"{tag} connect dialog")
    page.click("dialog .tile")
    page.fill("dialog input[type=password]", "")
    page.click("dialog .btn.pri")
    page.wait_for_selector("dialog .err span")
    audit(page, f"{tag} connect dialog, error")
    page.keyboard.press("Escape")
    visit("modeller/colab")
    audit(page, f"{tag} colab")


def keyboard(page):
    """A whole race without a mouse."""
    page.goto(URL + "#sohbet")
    page.wait_for_selector("#page h1", state="attached")
    page.keyboard.press("Tab")
    ok(focus(page) == "Skip to content", "keyboard: skip link comes first")
    page.keyboard.press("Enter")
    ok(page.evaluate("document.activeElement.closest('#page') !== null"), "keyboard: skip link moves into the page")
    page.goto(URL + "#modeller")
    page.wait_for_selector(".list button")
    page.evaluate("location.hash = 'yaris'")
    page.wait_for_selector(".suite")
    page.wait_for_timeout(500)
    ok(focus(page) == "Race", "keyboard: focus moves to the heading of a new page")
    page.set_viewport_size({"width": 1280, "height": 620})
    hidden = []
    for _ in range(60):  # 2.4.11: the sticky bar must not cover what has the focus
        page.keyboard.press("Tab")
        r = page.evaluate("(() => { const n = document.activeElement, r = n.getBoundingClientRect(), b = document.querySelector('.bar .btn').getBoundingClientRect(); return n.closest('.bar, header, body > a') || n === document.body || !r.height ? null : r.top > b.top - 4 })()")
        hidden += [focus(page)] if r else []
    ok(not hidden, f"keyboard: focus hidden behind the bar: {hidden[:3]}")
    page.set_viewport_size({"width": 1280, "height": 800})
    page.evaluate("document.querySelector('#page h1').focus()")
    ok(tab_to(page, "Start the race"), "keyboard: start button is reachable")
    page.keyboard.press("Enter")
    page.wait_for_selector("text=Finished", timeout=30000)
    page.wait_for_timeout(600)
    ok("The race is over" in page.text_content("#say"), "screen reader: the result is announced")
    ok(tab_to(page, "Question 1,"), "keyboard: answers are reachable")
    page.keyboard.press("ArrowRight")
    ok("Question 2," in focus(page), "keyboard: arrows move between answers")
    page.keyboard.press("Enter")
    page.wait_for_selector(".case.hit")
    ok(page.evaluate("document.activeElement.matches('.case.hit .q')"), "keyboard: opening an answer moves focus to it")
    ok(tab_to(page, "Mark "), "keyboard: scores can be corrected")
    before = focus(page)
    page.keyboard.press("Enter")
    page.wait_for_timeout(500)
    ok(focus(page).startswith("Mark ") and focus(page) != before, "keyboard: focus survives a redraw")
    page.evaluate("document.querySelector('.grp button').focus()")
    was = page.evaluate("document.activeElement.getAttribute('aria-expanded')")
    page.keyboard.press("Space")
    page.wait_for_timeout(200)
    ok(page.evaluate("document.activeElement.getAttribute('aria-expanded')") not in (None, was), "keyboard: rows open with Space and keep focus")
    small = page.evaluate("[...document.querySelectorAll('button:not(.step),a,input,select')].filter(n => n.offsetParent && (n.offsetWidth < 24 || n.offsetHeight < 24) && n.id !== 'skip').map(n => n.className + ':' + n.textContent.slice(0, 20) + ' ' + n.offsetWidth + 'x' + n.offsetHeight)")
    ok(not small, f"targets under 24px: {small}")
    page.add_style_tag(content="*{line-height:1.5!important;letter-spacing:.12em!important;word-spacing:.16em!important}p{margin-bottom:2em!important}")
    page.wait_for_timeout(300)
    ok(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "text spacing breaks the layout")


serve(fake, 9912)
serve(app, 8399)
with httpx.Client(base_url=URL, timeout=20) as c:
    pid = c.post("/api/providers", json={"name": "Demo", "base_url": "http://localhost:9912/v1"}).json()["id"]
    ids = [c.post("/api/models", json={"provider_id": pid, "model": m}).json()["id"] for m in ("model-a", "model-b")]
    # a Colab model next to an API one, with "same conditions" on: the race shows condition tags and the warning
    ids.append(c.post("/api/models", json={"provider_id": "colab", "model": "kurum/Model-base", "opts": {"base": True}}).json()["id"])
with sync_playwright() as p:
    b = p.chromium.launch()
    for lang in ("tr", "en"):
        for width in (1280, 320):
            ctx = b.new_context(viewport={"width": width, "height": 800}, locale=lang)
            ctx.add_init_script(f"localStorage.chat = ''; localStorage.race = '{json.dumps([ids[0], ids[2]])}'; localStorage.same = 'true'")
            page = ctx.new_page()
            page.on("pageerror", lambda e: problems.append(f"script error: {e}"))
            screens(page, lang, width)
            ctx.close()
    ctx = b.new_context(viewport={"width": 1280, "height": 800}, locale="en")
    page = ctx.new_page()
    page.on("pageerror", lambda e: problems.append(f"script error: {e}"))
    keyboard(page)
    b.close()
for x in dict.fromkeys(problems):
    print("FAIL", x)
print(f"{checked} checks, {len(dict.fromkeys(problems))} problems")
os._exit(bool(problems))
