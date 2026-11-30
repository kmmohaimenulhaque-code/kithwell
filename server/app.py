"""Kithwell HTTP server: stdlib http.server + SQLite WAL.

Serves web/ statically and a JSON API. Zero external dependencies.
Binds 127.0.0.1:8765 by default; PORT env var overrides the port.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from server.core import db as dbmod
from server.core.discharge import checklist_72h, diff_discharge
from server.core.medications import check_ddi, check_new_medication
from server.core.scribe import summarize_visit
from server.security.auto_updater import APP_VERSION, current_manifest
from server.security.logger import ZeroLeakLogger
from server.security.rate_limiter import SlidingWindowRateLimiter
from server.security.sanitizer import check_json_limits, safe_path, sanitize_string

ROOT = Path(__file__).resolve().parent.parent
if getattr(sys, "frozen", False):
    # PyInstaller one-file build: bundled data (web/, tokens/) is
    # extracted to sys._MEIPASS; user data must NOT live there.
    ROOT = Path(getattr(sys, "_MEIPASS"))
    DATA_DIR = Path.home() / ".kithwell" / "data"
else:
    DATA_DIR = ROOT / "data"
WEB_ROOT = ROOT / "web"
DB_PATH = DATA_DIR / "kithwell.db"
FSA_CAP_CENTS = 750_000  # 2026 Dependent Care FSA cap: $7,500

log = ZeroLeakLogger("kithwell")
limiter = SlidingWindowRateLimiter(max_requests=120, window_seconds=60.0)

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


def _conn():
    return dbmod.get_db(DB_PATH)


def _fhir_export(meds: list[dict]) -> dict:
    entries = []
    for med in meds:
        entries.append({
            "resource": {
                "resourceType": "MedicationStatement",
                "status": "active",
                "medicationCodeableConcept": {"text": med.get("name", "")},
                "dosage": [{"text": med.get("dose", "")}],
            }
        })
    return {"resourceType": "Bundle", "type": "collection", "entry": entries}


def _markdown_export(meds: list[dict]) -> str:
    lines = ["# Kithwell Care Binder", "", "## Medications", ""]
    for med in meds:
        lines.append(f"- **{med.get('name', '')}** {med.get('dose', '')} - {med.get('schedule', '')}")
    lines.append("")
    lines.append("Exported from Kithwell (local-first). Confirm all medicines with a clinician.")
    return "\n".join(lines)


def _csv_export(meds: list[dict]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["name", "dose", "schedule", "notes", "supply_days"])
    for med in meds:
        writer.writerow([med.get("name", ""), med.get("dose", ""), med.get("schedule", ""), med.get("notes", ""), med.get("supply_days", "")])
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # keep stdlib logging quiet; use ZeroLeakLogger
        log.info("%s - %s", self.address_string(), fmt % args)

    # -- helpers ---------------------------------------------------------
    def _send_json(self, status: int, payload: object, extra_headers: dict | None = None) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, status: int, body: str, content_type: str) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict | None:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 512_000:
            return None
        raw = self.rfile.read(length)
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        if not isinstance(obj, dict) or not check_json_limits(obj):
            return None
        return obj

    def _rate_limit(self) -> bool:
        ip = self.client_address[0] if self.client_address else "unknown"
        allowed, remaining, retry = limiter.allow(ip)
        if not allowed:
            self._send_json(429, {"error": "rate_limited"}, {"Retry-After": str(int(retry) + 1), "X-RateLimit-Remaining": "0"})
            return False
        return True

    # -- routing ---------------------------------------------------------
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/"):
            if not self._rate_limit():
                return
            self._handle_api_get(path, parsed)
            return
        self._serve_static(path)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if not path.startswith("/api/"):
            self._send_json(404, {"error": "not_found"})
            return
        if not self._rate_limit():
            return
        self._handle_api_post(path)

    def _handle_api_get(self, path: str, parsed) -> None:
        if path == "/api/health":
            self._send_json(200, {"status": "ok", "app": "kithwell", "version": APP_VERSION})
            return
        if path == "/api/medications":
            conn = _conn()
            try:
                meds = dbmod.list_medications(conn)
            finally:
                conn.close()
            self._send_json(200, {"medications": meds, "ddi_warnings": check_ddi([m["name"] for m in meds])})
            return
        if path == "/api/visits":
            conn = _conn()
            try:
                rows = conn.execute("SELECT * FROM visits ORDER BY id DESC LIMIT 50").fetchall()
                visits = [dict(r) for r in rows]
            finally:
                conn.close()
            self._send_json(200, {"visits": visits})
            return
        if path == "/api/handoff":
            conn = _conn()
            try:
                rows = conn.execute("SELECT * FROM handoffs ORDER BY id DESC LIMIT 50").fetchall()
                items = [dict(r) for r in rows]
            finally:
                conn.close()
            self._send_json(200, {"handoffs": items})
            return
        if path == "/api/fsa":
            conn = _conn()
            try:
                rows = conn.execute("SELECT * FROM fsa_entries ORDER BY id").fetchall()
                entries = [dict(r) for r in rows]
                total = sum(int(e.get("amount_cents", 0)) for e in entries)
            finally:
                conn.close()
            self._send_json(200, {"entries": entries, "cap_cents": FSA_CAP_CENTS, "spent_cents": total, "remaining_cents": FSA_CAP_CENTS - total})
            return
        if path == "/api/export":
            fmt = (parse_qs(parsed.query).get("format") or ["fhir"])[0].lower()
            conn = _conn()
            try:
                meds = dbmod.list_medications(conn)
            finally:
                conn.close()
            if fmt == "markdown":
                self._send_text(200, _markdown_export(meds), "text/markdown; charset=utf-8")
            elif fmt == "csv":
                self._send_text(200, _csv_export(meds), "text/csv; charset=utf-8")
            else:
                self._send_json(200, _fhir_export(meds))
            return
        if path == "/api/update":
            self._send_json(200, current_manifest())
            return
        self._send_json(404, {"error": "not_found"})

    def _handle_api_post(self, path: str) -> None:
        body = self._read_json()
        if body is None:
            self._send_json(400, {"error": "invalid_json"})
            return
        if path == "/api/medications":
            name = sanitize_string(body.get("name"), 200)
            if not name:
                self._send_json(400, {"error": "name_required"})
                return
            dose = sanitize_string(body.get("dose"), 200)
            schedule = sanitize_string(body.get("schedule"), 200)
            notes = sanitize_string(body.get("notes"), 1000)
            try:
                supply = int(body.get("supply_days", 30))
            except (TypeError, ValueError):
                supply = 30
            conn = _conn()
            try:
                existing = [m["name"] for m in dbmod.list_medications(conn)]
                med = dbmod.add_medication(conn, name, dose, schedule, notes, supply)
            finally:
                conn.close()
            warnings = check_new_medication(existing, name)
            self._send_json(201, {"medication": med, "ddi_warnings": warnings})
            return
        dose_match = re.fullmatch(r"/api/medications/(\d+)/dose", path)
        if dose_match:
            med_id = int(dose_match.group(1))
            status = sanitize_string(body.get("status"), 50).lower()
            if status not in {"taken", "missed", "skipped"}:
                self._send_json(400, {"error": "invalid_status"})
                return
            note = sanitize_string(body.get("note"), 500)
            conn = _conn()
            try:
                row = conn.execute("SELECT * FROM medications WHERE id = ?", (med_id,)).fetchone()
                if row is None:
                    self._send_json(404, {"error": "medication_not_found"})
                    return
                dose_row = dbmod.log_dose(conn, med_id, status, note)
            finally:
                conn.close()
            self._send_json(201, {"dose": dose_row})
            return
        if path == "/api/discharge/diff":
            home = body.get("home_meds") or []
            discharge = body.get("discharge_meds") or []
            if not isinstance(home, list) or not isinstance(discharge, list):
                self._send_json(400, {"error": "meds_must_be_lists"})
                return
            diff = diff_discharge(home, discharge)
            diff["checklist_72h"] = checklist_72h(diff)
            self._send_json(200, diff)
            return
        if path == "/api/visits":
            title = sanitize_string(body.get("title"), 200)
            notes = sanitize_string(body.get("notes"), 10000)
            result = summarize_visit(notes)
            conn = _conn()
            try:
                cur = conn.execute("INSERT INTO visits (title, notes, summary) VALUES (?, ?, ?)", (title, notes, result["summary"]))
                conn.commit()
                row = conn.execute("SELECT * FROM visits WHERE id = ?", (cur.lastrowid,)).fetchone()
                visit = dict(row)
            finally:
                conn.close()
            visit["scribe"] = result
            self._send_json(201, {"visit": visit})
            return
        if path == "/api/handoff":
            fields = {k: sanitize_string(body.get(k), 1000) for k in ("illness", "patient", "action", "situation", "synthesis")}
            conn = _conn()
            try:
                cur = conn.execute(
                    "INSERT INTO handoffs (illness, patient, action, situation, synthesis) VALUES (?, ?, ?, ?, ?)",
                    (fields["illness"], fields["patient"], fields["action"], fields["situation"], fields["synthesis"]),
                )
                conn.commit()
                row = conn.execute("SELECT * FROM handoffs WHERE id = ?", (cur.lastrowid,)).fetchone()
                item = dict(row)
            finally:
                conn.close()
            self._send_json(201, {"handoff": item})
            return
        if path == "/api/fsa":
            label = sanitize_string(body.get("label"), 200)
            try:
                amount = int(body.get("amount_cents", 0))
            except (TypeError, ValueError):
                self._send_json(400, {"error": "invalid_amount"})
                return
            category = sanitize_string(body.get("category"), 100) or "dependent-care"
            entry_date = sanitize_string(body.get("entry_date"), 20) or ""
            conn = _conn()
            try:
                cur = conn.execute("INSERT INTO fsa_entries (label, amount_cents, category, entry_date) VALUES (?, ?, ?, ?)", (label, amount, category, entry_date))
                conn.commit()
                row = conn.execute("SELECT * FROM fsa_entries WHERE id = ?", (cur.lastrowid,)).fetchone()
                entry = dict(row)
            finally:
                conn.close()
            self._send_json(201, {"entry": entry})
            return
        self._send_json(404, {"error": "not_found"})

    def _serve_static(self, path: str) -> None:
        if path in ("/", ""):
            path = "/index.html"
        target = safe_path(WEB_ROOT, path.lstrip("/"))
        if target is None or not target.is_file():
            index = WEB_ROOT / "index.html"
            if index.is_file():
                target = index
            else:
                self._send_json(404, {"error": "not_found"})
                return
        ctype = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if target.name == "sw.js":
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)


def main() -> None:
    port = int(os.environ.get("PORT", "8765"))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _conn().close()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    log.info("Kithwell %s listening on http://127.0.0.1:%s", APP_VERSION, port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("Kithwell shutting down")


if __name__ == "__main__":
    main()
