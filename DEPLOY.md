# Deploying Kithwell

## Local (full app, with API + SQLite)

Requires Python 3.11+ only, no external dependencies:

```bash
python3 run.py
```

Open http://127.0.0.1:8765

Data is stored in `data/kithwell.db` (SQLite WAL, local only).
Set `PORT` to change the port, e.g. `PORT=8080 python3 run.py`.

Run the audit and tests:

```bash
python3 scripts/security_audit.py
```

## Vercel (public demo, static frontend only)

The Vercel deployment serves `web/` as a static site. The Python API
does not run on Vercel, so the frontend works standalone: when any
`/api` fetch fails, all data (medications, dose log, visits, handoffs,
FSA entries) falls back to browser `localStorage`.

Deploy from the repo root:

```bash
vercel --prod
```

`vercel.json` at the repo root serves the static site from `web/`
(rewrites fall back to `web/index.html`), enables clean URLs, sends
`no-cache` for `sw.js`, and falls back unknown routes to `index.html`
(SPA fallback). No build step is needed; framework preset "Other".

Note: the static demo stores data only in the visitor's own browser.
For the full local-first app with the SQLite API, run `python3 run.py`.

## Releases (GitHub Release — Android, Linux, Windows, macOS, iOS)

Releases are built by `.github/workflows/release.yml` and published
**only** when a version tag is pushed, or from a manual dispatch:

```bash
git tag v0.1.0
git push origin v0.1.0
# or: Actions -> Kithwell Security Audit & Multi-Platform Release
#      -> Run workflow -> version 0.1.0
```

A push to `main` never creates a release. The current version is
`0.1.0` (`server/security/auto_updater.py` — `APP_VERSION`); bump it,
`package.json`, and `capacitor.config.json` together before tagging.

Every release contains:

| Asset | Runs on | Notes |
| --- | --- | --- |
| `Kithwell-<version>-x86_64.AppImage` | Linux (x86_64) | `chmod +x`, double-click. No install needed. |
| `Kithwell-<version>-linux-x86_64` + `.tar.gz` | Linux (x86_64) | PyInstaller one-file binary. Open http://127.0.0.1:8765. |
| `Kithwell-<version>-windows-x64.exe` + `.zip` | Windows 10/11 (x64) | Double-click. Open http://127.0.0.1:8765. |
| `Kithwell-<version>-macos-arm64.app.zip` (+ `.dmg` when built) | macOS Apple Silicon | Not code-signed/notarised: right-click → Open on first launch. |
| `Kithwell-<version>-android-release.aab` / `.apk` | Android | **Signed**, if the secrets below are set; otherwise the assets are named `*-unsigned.*`. |
| `Kithwell-<version>-android-unsigned.aab` / `.apk` | Android | Unsigned fallback (see signing). Sideload only; not for Google Play. |
| `Kithwell-<version>-ios-unsigned.ipa` | iPhone/iPad | **UNSIGNED — will NOT install on a real iPhone.** See iOS below. |
| `kithwell-v<version>-universal.zip` | Anywhere | Full source of this release. |
| `SHA256SUMS.txt`, `release-manifest.json` | — | Checksums; manifest is HMAC-signed (see `server/security/auto_updater.py`). |

Desktop builds are PyInstaller one-file builds of `run.py` (see
`packaging/README.md`). The desktop binary stores its SQLite database
in the user's data directory (`~/.kithwell/data/`), never inside the
binary, so data survives upgrades. Mobile builds are Capacitor shells
(`com.kithwell.app`) wrapping the same `web/` PWA — the app works
offline with `localStorage` when no Python API is present.

### Android signing

The release keystore is **not in the repo** and must never be
committed. It lives at `~/workspace/kithwell-signing/kithwell-release.keystore`
(alias `kithwell`, RSA 2048, 10,000 days). **Back it up offline and keep
it safe — losing it means Android updates can never be signed with
the same key again.** Its fingerprint and passwords are recorded in
`~/workspace/kithwell-signing/README.txt` (outside the repo).

To ship signed Android builds, add these four repository secrets
(Settings → Secrets and variables → Actions) — names only, never the
values in code or chat:

- `ANDROID_KEYSTORE_BASE64` — base64 of the keystore. Make it with:
  `python3 scripts/encode_keystore.py ~/workspace/kithwell-signing/kithwell-release.keystore`
- `ANDROID_KEYSTORE_PASSWORD` — the keystore password
- `ANDROID_KEY_ALIAS` — `kithwell`
- `ANDROID_KEY_PASSWORD` — the key password

If any of them is missing, CI still publishes the release, but the
Android assets are built unsigned and named `*-unsigned.*`, with a
warning in the job log and in the release notes. Unsigned builds
cannot be published to Google Play.

### iOS — unsigned only

The workflow builds an **unsigned** `.ipa`
(`xcodebuild archive CODE_SIGNING_ALLOWED=NO`). It will not install
on a real iPhone. A signed IPA needs an Apple Developer certificate
and provisioning profile from the maintainer's Apple Developer
account — that is not available in this workflow, and the iOS job
never fails the release if the archive step has problems. To ship a
real iPhone app, archive the Capacitor iOS project in Xcode with your
own Apple Developer account instead.

### After a release

- Verify `SHA256SUMS.txt` against the downloaded asset before
  installing it on someone else's device.
- The in-app auto-updater verifies `release-manifest.json` with
  HMAC-SHA256; set `KITHWELL_UPDATE_KEY` in production (see
  `server/security/auto_updater.py`).
