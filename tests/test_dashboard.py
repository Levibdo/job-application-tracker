"""Deterministic local-day boundaries, read-only counts, and filters."""
from datetime import date, datetime, timezone
import hashlib
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient
from tracker.api import create_api
from tracker.calendar import LocalCalendar
from tracker.db import initialize, connection

BASE = "http://127.0.0.1:18010"
UTC = timezone.utc
LEAP_EVE = datetime(2028, 3, 1, 2, 59, 59, tzinfo=UTC)
NEXT_DAY = datetime(2028, 3, 1, 3, 0, 0, tzinfo=UTC)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "synthetic.sqlite3"
        initialize(self.path)
        self.clock = LEAP_EVE
        self.c = TestClient(create_api(self.path, clock=lambda: self.clock), base_url=BASE,
                            client=("127.0.0.1", 1234))
        self.addCleanup(self.c.close)
        self.headers={"Origin":BASE,"X-CSRF-Token":self.c.get("/api/session").json()["csrf_token"]}

    def add(self, title, follow_up, *, mode="remote", stage="Applied"):
        o=self.c.post("/api/opportunities",json={"company":"Synthetic","title":title,"work_mode":mode},headers=self.headers)
        self.assertEqual(o.status_code,201,o.text)
        a=self.c.post("/api/applications",json={"opportunity_id":o.json()["id"],"applied_date":"2028-02-27",
                                               "next_follow_up_date":follow_up},headers=self.headers)
        self.assertEqual(a.status_code,201,a.text)
        if stage=="Hired":
            a=self.move(a.json(),"Offer")
        if stage!="Applied":
            a=self.move(a.json(),stage)
        return a.json()

    def move(self, app, stage):
        r=self.c.post(f"/api/applications/{app['id']}/transitions",json={"expected_stage":app["stage"],
                       "expected_event_id":app["current_event_id"],"to_stage":stage},headers=self.headers)
        self.assertEqual(r.status_code,200,r.text)
        return r

    def report(self):
        r=self.c.get("/api/dashboard")
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def rows(self,**params):
        r=self.c.get("/api/applications",params=params)
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def seed(self):
        self.add("Overdue","2028-02-28",stage="Screening")
        self.add("Today","2028-02-29",stage="Assessment")
        self.add("Upcoming","2028-03-01",mode="hybrid",stage="Interview")
        self.add("No date",None,stage="Offer")
        self.add("Hired","2028-02-28",stage="Hired")
        self.add("Rejected","2028-02-29",stage="Rejected")
        self.add("Withdrawn",None,stage="Withdrawn")
        self.add("Applied","2028-03-05")

    def test_empty_dashboard_zeros_not_missing(self):
        d=self.report()
        self.assertEqual(d["as_of"],"2028-02-29")
        self.assertEqual(d["timezone"],"America/Fortaleza")
        self.assertEqual(d["total_applications"],0)
        self.assertEqual(d["active_applications"],0)
        self.assertEqual(d["terminal_applications"],0)
        self.assertEqual(len(d["stage_counts"]),8)
        self.assertEqual(d["due_counts"],{"overdue":0,"today":0,"upcoming":0,"not_scheduled":0})
        self.assertTrue(all(v==0 for v in d["stage_counts"].values()))

    def test_reconcile_all_stages_and_due_counts(self):
        self.seed()
        d=self.report()
        self.assertEqual(d["total_applications"],8)
        self.assertEqual(d["active_applications"],5)
        self.assertEqual(d["terminal_applications"],3)
        self.assertEqual(set(d["stage_counts"].values()),{1})
        self.assertEqual(d["due_counts"],{"overdue":1,"today":1,"upcoming":2,"not_scheduled":1})
        self.assertEqual(sum(d["stage_counts"].values()),d["total_applications"])
        self.assertEqual(sum(d["due_counts"].values()),d["active_applications"])
        self.assertEqual(d["active_applications"]+d["terminal_applications"],d["total_applications"])
        self.assertEqual(len([r for r in self.rows() if r["due_state"]=="terminal"]),3)

    def test_filtered_results_equal_dashboard_counts(self):
        self.seed()
        d=self.report()
        for state,count in d["due_counts"].items():
            with self.subTest(state=state):
                rows=self.rows(due_state=state)
                self.assertEqual(len(rows),count)
                self.assertTrue(all(r["due_state"]==state and r["due_as_of"]==d["as_of"] for r in rows))
        self.assertEqual([r["title"] for r in self.rows(due_state="upcoming",work_mode="hybrid",stage="Interview",q="upcom")],["Upcoming"])
        self.assertEqual(self.rows(due_state="overdue",stage="Hired"),[])
        self.assertEqual(len(self.rows(due_state="upcoming",limit=1)),1)
        self.assertEqual(len(self.rows(due_state="upcoming",limit=1,offset=1)),1)
        self.assertEqual(self.rows(due_state="upcoming",offset=2),[])

    def test_leap_day_and_local_midnight(self):
        self.seed()
        before=self.report()
        self.clock=NEXT_DAY
        after=self.report()
        self.assertEqual((before["as_of"],after["as_of"]),("2028-02-29","2028-03-01"))
        self.assertEqual(after["due_counts"],{"overdue":2,"today":1,"upcoming":1,"not_scheduled":1})
        self.assertEqual([r["title"] for r in self.rows(due_state="today")],["Upcoming"])
        self.assertEqual(before["stage_counts"],after["stage_counts"])

    def test_configurable_timezone_and_year_boundary(self):
        stamp=datetime(2027,1,1,2,0,tzinfo=UTC)
        self.assertEqual(LocalCalendar(clock=lambda:stamp).today(),date(2026,12,31))
        self.assertEqual(LocalCalendar("UTC",clock=lambda:stamp).today(),date(2027,1,1))
        self.add("UTC today","2028-03-01")
        with TestClient(create_api(self.path,timezone="UTC",clock=lambda:LEAP_EVE),base_url=BASE,client=("127.0.0.1",1234)) as c:
            d=c.get("/api/dashboard").json()
            self.assertEqual((d["timezone"],d["as_of"],d["due_counts"]["today"]),("UTC","2028-03-01",1))

    def test_invalid_timezone_and_naive_clock_fail_closed(self):
        with self.assertRaises(ValueError):
            create_api(self.path,timezone="Invalid/Zone")
        with self.assertRaises(ValueError):
            LocalCalendar(clock=lambda:datetime(2027,1,1)).today()
        with TestClient(create_api(self.path,clock=lambda:datetime(2027,1,1)),base_url=BASE,client=("127.0.0.1",1234)) as c:
            self.assertEqual(c.get("/api/dashboard").status_code,503)
            self.assertEqual(c.get("/api/applications").status_code,503)

    def test_follow_up_edits_and_terminal_exclusions(self):
        app=self.add("Synthetic active","2028-03-01")
        self.assertEqual(self.report()["due_counts"]["upcoming"],1)
        r=self.c.patch(f"/api/applications/{app['id']}",json={"next_follow_up_date":None},headers=self.headers)
        self.assertEqual(r.status_code,200)
        self.assertEqual(self.report()["due_counts"]["not_scheduled"],1)
        self.move(r.json(),"Withdrawn")
        self.assertTrue(all(n==0 for n in self.report()["due_counts"].values()))
        self.assertEqual(self.report()["terminal_applications"],1)
        self.assertEqual(self.rows(due_state="not_scheduled"),[])

    def test_no_writes_and_no_implicit_reminders(self):
        self.seed()
        def snapshot():
            with connection(self.path) as db:
                return [list(map(tuple,db.execute(f"SELECT * FROM {table} ORDER BY id"))) for table in
                        ("opportunities","applications","stage_events")]
        before = snapshot()
        file_hash = hashlib.sha256(self.path.read_bytes()).hexdigest()
        for clock in [LEAP_EVE,NEXT_DAY]:
            self.clock=clock
            self.report()
            self.rows(due_state="overdue")
            self.rows()
        self.assertEqual(snapshot(),before)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(),file_hash)

    def test_unsent_opportunities_excluded_and_security(self):
        r=self.c.post("/api/opportunities",json={"company":"Synthetic","title":"Not applied"},headers=self.headers)
        self.assertEqual(r.status_code,201)
        self.assertEqual(self.report()["total_applications"],0)
        self.assertEqual(self.c.get("/api/applications?due_state=terminal").status_code,422)
        self.assertEqual(self.c.get("/api/applications?due_state=invalid").status_code,422)
        for url in ["/api/dashboard","/api/applications?due_state=today"]:
            self.assertEqual(self.c.get(url,headers={"Host":"example.invalid"}).status_code,403)
            self.assertEqual(self.c.get(url,headers={"Origin":"https://example.invalid"}).status_code,403)
            self.assertEqual(self.c.get(url).headers["cache-control"],"no-store")
        self.assertEqual(self.c.post("/api/dashboard",json={},headers=self.headers).status_code,405)


if __name__=="__main__":
    unittest.main()
