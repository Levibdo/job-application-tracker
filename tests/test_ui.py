"""Static routes, API metadata, and security contracts for the browser."""
from pathlib import Path
import tempfile
import unittest
from fastapi.testclient import TestClient
from tracker.api import create_api, SECURITY
from tracker.db import initialize

BASE = "http://127.0.0.1:18010"


class UITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = Path(self.tmp.name) / "synthetic.sqlite3"
        initialize(p)
        self.c = TestClient(create_api(p), base_url=BASE, client=("127.0.0.1", 1234))
        self.addCleanup(self.c.close)
        self.headers = {"Origin": BASE, "X-CSRF-Token": self.c.get("/api/session").json()["csrf_token"]}

    def test_static_routes_headers_and_no_inline_scripts(self):
        for route, kind in [("/", "text/html"), ("/app.js", "text/javascript"), ("/app.css", "text/css")]:
            with self.subTest(route=route):
                response = self.c.get(route)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.headers["content-type"].startswith(kind))
                for h, v in SECURITY.items():
                    self.assertEqual(response.headers[h], v)
                self.assertEqual(self.c.get(route, headers={"Host": "example.invalid"}).status_code, 403)
        root = self.c.get("/").text
        self.assertIn('<script src="/app.js" defer></script>', root)
        self.assertIn('href="/app.css"', root)
        self.assertNotIn("<script>", root)
        self.assertNotIn("onclick=", root)
        self.assertNotIn("localStorage", self.c.get("/app.js").text)
        self.assertNotIn("innerHTML", self.c.get("/app.js").text)
        self.assertEqual(self.c.get("/tracker/db.py").status_code, 404)
        self.assertEqual(self.c.get("/requirements.lock").status_code, 404)

    def test_application_link_and_stage_metadata(self):
        o = self.c.post("/api/opportunities", json={"company":"Synthetic", "title":"Role"}, headers=self.headers)
        self.assertEqual(o.status_code,201)
        self.assertIsNone(o.json()["application_id"])
        a = self.c.post("/api/applications", json={"opportunity_id":o.json()["id"],"applied_date":"2027-01-01"},headers=self.headers)
        self.assertEqual(a.status_code,201)
        self.assertEqual(self.c.get("/api/opportunities/1").json()["application_id"],a.json()["id"])
        self.assertEqual(self.c.get("/api/opportunities").json()[0]["application_id"],a.json()["id"])
        stages=self.c.get("/api/stages").json()
        self.assertEqual(len(stages),8)
        self.assertIn("Assessment",stages["Interview"])
        self.assertEqual(stages["Hired"],[])
        self.assertEqual(stages["Rejected"],[])
        self.assertEqual(stages["Withdrawn"],[])
        self.assertEqual(self.c.get("/api/stages",headers={"Origin":"https://example.invalid"}).status_code,403)


if __name__ == "__main__":
    unittest.main()
