"""Starts a packaged Parkur the way a user would: the terminal commands, the MCP server and the window.

    python tests/smoke.py dist/Parkur/Parkur
"""
import asyncio
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

app = Path(sys.argv[1]).resolve()
console = app.with_name("parkur-mcp.exe") if sys.platform == "win32" else app
env = os.environ | {"PARKUR_HOME": tempfile.mkdtemp(), "PARKUR_KEYS": "file", "PARKUR_PORT": "8398", "LANG": "en_US.UTF-8"}

legal = app.parents[1] / "Resources" if sys.platform == "darwin" else app.parent
assert "MIT License" in (legal / "LICENSE").read_text("utf-8")
others = (legal / "THIRD_PARTY_LICENSES.txt").read_text("utf-8")
assert all(f"\n{name}" in others for name in ("Python 3", "pywebview", "tokenizers", "openssl", "marked", "Roboto")), "a licence is missing"
print("licences are included")

out = subprocess.run([console, "list"], env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
assert out.returncode == 0 and "guardrail-en" in out.stdout, (out.stdout, out.stderr)
print("terminal works")


async def assistant():
    async with Client(stdio_client(StdioServerParameters(command=str(console), args=["--mcp"], env=env))) as c:
        assert len((await c.list_tools()).tools) == 8
asyncio.run(assistant())
print("MCP works")

p = subprocess.Popen([app], env=env)
page = ""
for _ in range(60):
    time.sleep(1)
    try:
        page = urllib.request.urlopen("http://localhost:8398/", timeout=5).read().decode()
        break
    except OSError:
        assert p.poll() is None, f"Parkur closed by itself with code {p.returncode}"
assert "Parkur" in page
time.sleep(12)
assert p.poll() is None, "Parkur closed by itself"
shot = {"darwin": ["screencapture", "-x", "window.png"],
        "win32": ["powershell", "-Command", "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $b=[Windows.Forms.Screen]::PrimaryScreen.Bounds; $i=New-Object Drawing.Bitmap $b.Width,$b.Height; [Drawing.Graphics]::FromImage($i).CopyFromScreen(0,0,0,0,$i.Size); $i.Save('window.png')"]}.get(sys.platform)
if shot:
    subprocess.run(shot, timeout=60)
p.kill()
print("app works")
