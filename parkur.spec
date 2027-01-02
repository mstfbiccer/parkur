# pyinstaller --noconfirm parkur.spec
import shutil
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

sys.path.insert(0, str(Path(SPECPATH, "licenses")))
import notices

a = Analysis(["desktop.py"], datas=[("parkur/web", "parkur/web"), ("parkur/suites", "parkur/suites"), *copy_metadata("mcp")],
             hiddenimports=collect_submodules("uvicorn") + ["parkur.mcp_server", "parkur.cli"], excludes=["tkinter", "pytest", "setuptools", "readline"])
legal = [Path(SPECPATH, "LICENSE"), Path(workpath, "THIRD_PARTY_LICENSES.txt")]
legal[1].write_text(notices.build([src for toc in (a.pure, a.binaries, a.datas) for _, src, _ in toc]), "utf-8")
if sys.platform == "darwin":  # inside the app, in Contents/Resources
    a.datas += [(f.name, str(f), "DATA") for f in legal]
icon = {"darwin": "assets/parkur.icns", "win32": "assets/parkur.ico"}.get(sys.platform)
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Parkur", console=False, icon=icon)
extra = [EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="parkur-mcp", console=True, icon=icon)] if sys.platform == "win32" else []
coll = COLLECT(exe, *extra, a.binaries, a.datas, name="Parkur")
if sys.platform != "darwin":  # next to the program
    for f in legal:
        shutil.copy(f, Path(DISTPATH, "Parkur", f.name))
if sys.platform == "darwin":
    app = BUNDLE(coll, name="Parkur.app", icon=icon, bundle_identifier="io.github.mstfbiccer.parkur", info_plist={
        "CFBundleShortVersionString": "0.1.1", "NSHighResolutionCapable": True,
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        "NSAppleEventsUsageDescription": "Colab girişi için Terminal penceresi açar."})
