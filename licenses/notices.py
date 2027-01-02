"""Collects the licence texts of everything inside a package. parkur.spec calls it during the build.

The .txt files here cover what Python packages do not bring themselves: libraries compiled into Python,
and packages that forgot their licence file. A name that starts with an operating system is used only there.
"""
import os
import sys
from importlib.metadata import distributions
from pathlib import Path

HERE = Path(__file__).parent
SYSTEM = {"darwin": "macos", "win32": "windows"}.get(sys.platform, "linux")
NAMES = ("licen", "copying", "notice", "authors", "copyright")


def _key(path):
    return os.path.normcase(os.path.realpath(path))


def _python():
    for folder in (Path(os.__file__).parent, Path(sys.base_prefix)):
        for name in ("LICENSE.txt", "LICENSE"):
            if (folder / name).is_file():
                return (folder / name).read_text("utf-8", "replace")
    raise SystemExit("Python's own licence file was not found")


def build(sources):
    """sources: paths of the files that go into the package. Returns the text; stops the build if a licence is missing."""
    used, parts = {_key(s) for s in sources if s}, [("Python " + sys.version.split()[0], _python())]
    for d in sorted(distributions(), key=lambda d: d.metadata["Name"].lower()):
        name, files = d.metadata["Name"], d.files or []
        if name == "parkur" or not any(_key(f.locate()) in used for f in files if ".dist-info" not in str(f)):
            continue
        found = [f.locate() for f in files if ".dist-info" in str(f) and any(n in f.name.lower() for n in NAMES)]
        found = found or [HERE / ("macos-pyobjc.txt" if name.startswith("pyobjc") else name.lower().replace("_", "-") + ".txt")]
        if not all(Path(f).is_file() for f in found):
            raise SystemExit(f"{name} has no licence file. Add its text as licenses/{name.lower()}.txt")
        parts.append((f"{name} {d.version}", "\n\n".join(Path(f).read_text("utf-8", "replace").strip() for f in found)))
    for f in sorted([*HERE.glob("native-*.txt"), *HERE.glob(f"{SYSTEM}-*.txt"), *(HERE.parent / "parkur/web").glob("*/LICENSE-*.txt")]):
        if f.name != "macos-pyobjc.txt":
            parts.append((f.stem.removeprefix("native-").removeprefix("LICENSE-"), f.read_text("utf-8")))
    line = "=" * 78
    head = "Parkur is MIT licensed, see LICENSE. This package also contains the work of others, listed below with their licences.\n"
    return head + "".join(f"\n{line}\n{title}\n{line}\n\n{text.strip()}\n" for title, text in parts)
