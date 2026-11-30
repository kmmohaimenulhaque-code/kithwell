"""App tests: DB layer, exports, and live HTTP endpoints on an ephemeral port."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server.core import db as dbmod
from server.core.medications import check_ddi


def _request(url, method="GET", payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            body = resp.read().decode()
            return resp.status, body
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


class TestDb(unittest.TestCase):
    def test_add_and_list_medication_and_dose(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn = dbmod.get_db(Path(tmp) / "test.db")
            med = dbmod.add_medication(conn, "Warfarin", "5 mg", "evening")
            self.assertEqual(med["name"], "Warfarin")
            self.assertEqual(len(dbmod.list_medications(conn)), 1)
            dose = dbmod.log_dose(conn, med["id"], "taken")
            self.assertEqual(dose["status"], "taken")
            conn.close()

    def test_ddi_helper(self):
        self.assertEqual(len(check_ddi(["warfarin", "aspirin"])), 1)


class TestHttpApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server.app as appmod
        cls._tmp = tempfile.TemporaryDirectory()
        appmod.DB_PATH = Path(cls._tmp.name) / "kithwell.db"
        from http.server import ThreadingHTTPServer
        cls._server = ThreadingHTTPServer(("127.0.0.1", 0), appmod.Handler)
        cls.port = cls._server.server_address[1]
        cls._thread = threading.Thread(target=cls._server.serve_forever, daemon=True)
        cls._thread.start()

    @classmethod
    def tearDownClass(cls):
        cls._server.shutdown()
        cls._server.server_close()
        cls._tmp.cleanup()

    def base(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def test_health(self):
        status, body = _request(self.base("/api/health"))
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "ok")

    def test_medications_crud_and_dose(self):
        status, body = _request(self.base("/api/medications"), "POST", {"name": "Warfarin", "dose": "5 mg", "schedule": "evening"})
        self.assertEqual(status, 201)
        med = json.loads(body)["medication"]
        status, body = _request(self.base("/api/medications"))
        self.assertEqual(status, 200)
        self.assertTrue(any(m["name"] == "Warfarin" for m in json.loads(body)["medications"]))
        status, body = _request(self.base(f"/api/medications/{med['id']}/dose"), "POST", {"status": "taken"})
        self.assertEqual(status, 201)
        status, _ = _request(self.base("/api/medications/999999/dose"), "POST", {"status": "taken"})
        self.assertEqual(status, 404)

    def test_discharge_diff_endpoint(self):
        status, body = _request(self.base("/api/discharge/diff"), "POST", {
            "home_meds": [{"name": "Metformin", "dose": "500 mg"}],
            "discharge_meds": [{"name": "Amlodipine", "dose": "5 mg"}],
        })
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["counts"]["silent_omissions"], 1)
        self.assertTrue(data["checklist_72h"])

    def test_exports(self):
        _request(self.base("/api/medications"), "POST", {"name": "ExportMed", "dose": "1 mg"})
        for fmt in ("fhir", "markdown", "csv"):
            status, body = _request(self.base(f"/api/export?format={fmt}"))
            self.assertEqual(status, 200, fmt)
            self.assertTrue(body)
        self.assertIn("MedicationStatement", _request(self.base("/api/export?format=fhir"))[1])

    def test_fsa_and_handoff_and_visits(self):
        status, _ = _request(self.base("/api/fsa"), "POST", {"label": "Daycare", "amount_cents": 10000})
        self.assertEqual(status, 201)
        status, body = _request(self.base("/api/fsa"))
        self.assertEqual(json.loads(body)["cap_cents"], 750000)
        status, _ = _request(self.base("/api/handoff"), "POST", {"illness": "stable", "patient": "Mum", "action": "monitor", "situation": "home", "synthesis": "understood"})
        self.assertEqual(status, 201)
        status, _ = _request(self.base("/api/visits"), "POST", {"title": "Checkup", "notes": "Blood pressure was normal. Next appointment is Tuesday."})
        self.assertEqual(status, 201)

    def test_static_index(self):
        status, body = _request(self.base("/"))
        self.assertEqual(status, 200)
        self.assertIn("Kithwell", body)

    def test_update_endpoint(self):
        status, body = _request(self.base("/api/update"))
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["version"], "0.1.0")


if __name__ == "__main__":
    unittest.main()
