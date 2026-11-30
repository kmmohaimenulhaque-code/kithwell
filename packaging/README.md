# Kithwell desktop packaging

Kithwell is a stdlib-only Python app (`run.py` + `server/`) serving the
vanilla web PWA in `web/`. Desktop builds are produced with PyInstaller
(one-file), from the same spec on all three desktop platforms. No build
step is needed for the web files themselves.

## Build locally

From the repo root, with Python 3.11+:

```bash
pip install pyinstaller
pyinstaller packaging/kithwell.spec
```

Outputs (in `dist/`, never committed):

| Platform | Output | Run it |
| --- | --- | --- |
| Linux | `dist/kithwell` | `./dist/kithwell`, then open http://127.0.0.1:8765 |
| Windows | `dist/kithwell.exe` | Double-click `kithwell.exe`, then open http://127.0.0.1:8765 |
| macOS | `dist/Kithwell.app` | Double-click `Kithwell.app`, then open http://127.0.0.1:8765 |

Set `PORT` to change the port, e.g. `PORT=8080 ./dist/kithwell`.

## How it works

- `packaging/kithwell.spec` bundles `web/` and `tokens/` as data files
  and lists every `server.*` module as a hidden import, so PyInstaller
  does not miss them.
- At runtime the frozen app detects `sys.frozen` (see `server/app.py`):
  static files are read from PyInstaller's temp dir (`sys._MEIPASS`),
  while the SQLite database lives in the user's data directory
  (`~/.kithwell/data/kithwell.db` on Linux/macOS,
  `%USERPROFILE%\.kithwell\data\kithwell.db` on Windows). User data
  therefore survives an app upgrade and is never bundled into the binary.
- On Windows/macOS the build is windowed (`console=False`), so no
  terminal window pops up. On Linux the console stays, so the user can
  see the listening URL in the terminal.
- The macOS build also produces a `Kithwell.app` bundle
  (`com.kithwell.app`). It is **not code-signed or notarised** in CI —
  on first launch macOS may warn about an unidentified developer;
  right-click → Open, or sign it with an Apple Developer certificate
  before distributing it widely.

## Linux AppImage

CI builds the AppImage from the PyInstaller binary (see
`.github/workflows/release.yml`): it wraps `dist/kithwell` with
`appimagetool` into `Kithwell-<version>-x86_64.AppImage`. To build one
by hand:

```bash
# after: pyinstaller packaging/kithwell.spec
mkdir -p Kithwell.AppDir/usr/bin
cp dist/kithwell Kithwell.AppDir/usr/bin/
cp web/icon-512.svg Kithwell.AppDir/kithwell.svg   # placeholder icon
cat > Kithwell.AppDir/kithwell.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Kithwell
Exec=kithwell
Icon=kithwell
Categories=Utility;
EOF
./appimagetool-x86_64.AppImage Kithwell.AppDir Kithwell-0.1.0-x86_64.AppImage
chmod +x Kithwell-0.1.0-x86_64.AppImage
```

## Troubleshooting

- `ModuleNotFoundError: server...` in a frozen build: the hidden
  imports in the spec cover `server.*`; re-run with a clean build
  (`rm -rf build dist` first).
- Port already in use: another Kithwell (or something else) is on
  8765 — set `PORT` to another port.
- The app starts but the page is blank: the bundled `web/` files were
  not found — check the build log for `web` in the datas list.
