# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Kithwell (desktop: Linux / Windows / macOS).

One-file build from run.py. The web PWA (web/) and design tokens
(tokens/) are bundled as data files and are found at runtime via
sys._MEIPASS (see server/app.py frozen-path handling). The SQLite
database is NOT bundled: at runtime it lives in the user's data
directory (~/.kithwell/data), so a user's data survives upgrades.

Build (from the repo root, Python 3.11+):

    pip install pyinstaller
    pyinstaller packaging/kithwell.spec

Output:
    dist/kithwell            (Linux)
    dist/kithwell.exe        (Windows)
    dist/Kithwell.app        (macOS, windowed build)

Do not commit dist/ or build/ — they are build outputs (see .gitignore).
"""

import os
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent  # repo root (packaging/ is one level down)

# On Windows/macOS a console window would pop up next to the app; the
# server logs to its log file/stdout instead. On Linux keep the console
# so the user can see the http://127.0.0.1:8765 URL.
IS_WINDOWED = sys.platform in ("win32", "darwin")

a = Analysis(
    [str(ROOT / "run.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        (str(ROOT / "web"), "web"),
        (str(ROOT / "tokens"), "tokens"),
    ],
    hiddenimports=[
        "server",
        "server.app",
        "server.core",
        "server.core.db",
        "server.core.discharge",
        "server.core.medications",
        "server.core.scribe",
        "server.security",
        "server.security.auto_updater",
        "server.security.logger",
        "server.security.rate_limiter",
        "server.security.sanitizer",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="kithwell",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=not IS_WINDOWED,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

if sys.platform == "darwin":
    app = BUNDLE(
        exe,
        name="Kithwell.app",
        icon=None,
        bundle_identifier="com.kithwell.app",
        info_plist={
            "CFBundleShortVersionString": os.environ.get("KITHWELL_VERSION", "0.1.0"),
            "CFBundleVersion": os.environ.get("KITHWELL_VERSION", "0.1.0"),
            "NSHighResolutionCapable": True,
        },
    )
