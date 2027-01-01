"""Transition matrix, optimistic concurrency, and timeline integrity."""
import concurrent.futures
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from tracker.api import create_api
from tracker.db import initialize, connection

BASE = "http://127.0.0.1:18010"

ALLOWED = {
    "Applied": {"Screening", "Assessment", "Interview", "Offer", "Rejected", "Withdrawn"},
    "Screening": {"Assessment", "Interview", "Offer", "Rejected", "Withdrawn"},
    "Assessment": {"Interview", "Offer", "Rejected", "Withdrawn"},
    "Interview": {"Assessment", "Offer", "Rejected", "Withdrawn"},
    "Offer": {"Hired", "Rejected", "Withdrawn"},
    "Hired": set(), "Rejected": set(), "Withdrawn": set(),
}


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "synthetic.sqlite"
        initialize(self.path)
        self.client = TestClient(create_api(self.path), base_url=BASE, client=("127.0.0.1", 1234))
        self.addCleanup(self.client.close)
        self.headers = {"Origin": BASE, "X-CSRF-Token": self.client.get("/api/session").json()["csrf_token"]}
        self.a = self.make_app("A")

    def post(self, route, data):
        return self.client.post(route, json=data, headers=self.headers)

    def make_app(self, title):
        o = self.post("/api/opportunities", {"company": "Synthetic", "title": title})
        self.assertEqual(o.status_code, 201, o.text)
        a = self.post("/api/applications", {"opportunity_id": o.json()["id"], "applied_date": "2027-01-01"})
        self.assertEqual(a.status_code, 201, a.text)
        return a.json()

    def change(self, state, target, **extra):
        return self.post(f"/api/applications/{state['id']}/transitions", {
            "expected_stage": state["stage"], "expected_event_id": state["current_event_id"],
            "to_stage": target, **extra,
        })

    def get_history(self, id=1, params=None):
        r = self.client.get(f"/api/applications/{id}/history", params=params)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def stage_of(self, state):
        return self.client.get(f"/api/applications/{state['id']}").json()

    def move(self, state, target, **extra):
        r = self.change(state, target, **extra)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["stage"], target)
        return r.json()

    def reach(self, state, stage):
        if stage == "Applied":
            return state
        if stage == "Hired":
            state = self.move(state, "Offer")
        return self.move(state, stage)

    def test_every_matrix_pair(self):
        for source, allowed in ALLOWED.items():
            for target in ALLOWED:
                with self.subTest(source=source, target=target):
                    a = self.reach(self.make_app(f"{source}-{target}"), source)
                    before = self.get_history(a["id"])
                    r = self.change(a, target)
                    self.assertEqual(r.status_code, 200 if target in allowed else 409)
                    after = self.get_history(a["id"])
                    if target in allowed:
                        self.assertEqual(after[:-1], before)
                        self.assertEqual((after[-1]["from_stage"], after[-1]["to_stage"]), (source, target))
                    else:
                        self.assertEqual(after, before)
                        self.assertEqual(self.stage_of(a), a)

    def test_stale_revision_after_cycle(self):
        first = self.move(self.a, "Interview")
        after = self.move(self.move(first, "Assessment"), "Interview")
        self.assertEqual(self.change(first, "Offer").status_code, 409)
        self.assertEqual(self.stage_of(after), after)
        self.assertEqual(len(self.get_history()), 4)

    def test_concurrent_competing_transitions(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(lambda target: self.change(self.a, target).status_code, ["Screening", "Assessment"]))
        self.assertEqual(sorted(codes), [200, 409])
        events = self.get_history()
        self.assertEqual(len(events), 2)
        self.assertEqual(self.stage_of(self.a)["stage"], events[-1]["to_stage"])

    def test_rollback_on_event_failure(self):
        with connection(self.path, write=True) as db:
            db.execute("CREATE TRIGGER test_fail BEFORE INSERT ON stage_events BEGIN SELECT RAISE(ABORT,'synthetic failure'); END")
        before = self.get_history()
        self.assertEqual(self.change(self.a, "Interview").status_code, 409)
        self.assertEqual(self.stage_of(self.a), self.a)
        self.assertEqual(self.get_history(), before)

    def test_history_pagination_isolation_and_reason(self):
        b = self.make_app("B")
        a = self.move(self.a, "Interview", reason="Synthetic interview")
        a = self.move(a, "Assessment")
        self.move(b, "Screening")
        events = self.get_history()
        self.assertEqual([x["to_stage"] for x in events], ["Applied", "Interview", "Assessment"])
        self.assertEqual(events[1]["reason"], "Synthetic interview")
        self.assertEqual(self.get_history(params={"limit": 1, "offset": 1}), events[1:2])
        self.assertEqual(self.get_history(params={"offset": 3}), [])
        self.assertEqual(len(self.get_history(b["id"])), 2)

    def test_metadata_edit_dates_and_history(self):
        a = self.move(self.a, "Interview")
        before = self.get_history()
        for date in ["2026-12-01", "2027-01-01", "2027-02-01", None]:
            r = self.client.patch("/api/applications/1", json={"next_follow_up_date": date}, headers=self.headers)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["next_follow_up_date"], date)
            self.assertEqual(r.json()["current_event_id"], a["current_event_id"])
        for value in ["2027-02-29", "2027-01-01T00:00:00", 123]:
            self.assertEqual(self.client.patch("/api/applications/1", json={"next_follow_up_date": value}, headers=self.headers).status_code, 422)
        self.assertEqual(self.get_history(), before)

    def test_invalid_payloads_and_missing(self):
        for extra in [{"reason": " "}, {"reason": "a"*1001}, {"reason": "\x00"},
                      {"expected_event_id": True}, {"expected_event_id": 0}, {"expected_stage": "Invalid"},
                      {"occurred_at": "2020-01-01"}, {"to_stage": "invalid"}]:
            self.assertEqual(self.change(self.a, "Screening", **extra).status_code, 422, extra)
        self.assertEqual(self.post("/api/applications/1/transitions", {"to_stage": "Offer"}).status_code, 422)
        self.assertEqual(self.change({**self.a, "id": 999}, "Offer").status_code, 404)
        self.assertEqual(self.client.get("/api/applications/999/history").status_code, 404)
        for q in ["limit=0", "limit=101", "offset=-1"]:
            self.assertEqual(self.client.get("/api/applications/1/history?"+q).status_code, 422)
        self.assertEqual(len(self.get_history()), 1)

    def test_existing_guard_and_append_only_api(self):
        route = "/api/applications/1/transitions"
        body = {"expected_stage": "Applied", "expected_event_id": self.a["current_event_id"], "to_stage": "Interview"}
        self.assertEqual(self.client.post(route, json=body).status_code, 403)
        self.assertEqual(self.client.post(route, json=body, headers={**self.headers, "Origin": "https://example.invalid"}).status_code, 403)
        self.assertEqual(self.client.get("/api/applications/1/history", headers={"Host": "example.invalid"}).status_code, 403)
        self.assertEqual(self.client.patch("/api/applications/1/history/1", json={"reason": "rewrite"}, headers=self.headers).status_code, 404)
        self.assertEqual(self.client.delete("/api/applications/1/history/1").status_code, 405)
        self.assertEqual(len(self.get_history()), 1)

    def test_restart_persistence_and_clock_regression(self):
        a = self.move(self.a, "Interview")
        with patch("tracker.service.now", return_value="2000-01-01T00:00:00.000000+00:00"):
            self.move(a, "Assessment")
        before = self.get_history()
        self.assertEqual(before[1]["occurred_at"], before[2]["occurred_at"])
        initialize(self.path)
        with TestClient(create_api(self.path), base_url=BASE, client=("127.0.0.1", 1234)) as c:
            self.assertEqual(c.get("/api/applications/1/history").json(), before)
            self.assertEqual(c.get("/api/applications/1").json()["stage"], "Assessment")

if __name__ == "__main__":
    unittest.main()
