import concurrent.futures
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from fastapi.testclient import TestClient
from tracker.api import create_api
from tracker.db import initialize, connection

BASE="http://127.0.0.1:18010"
class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"demo.sqlite3"
        initialize(self.path)
        self.client=TestClient(create_api(self.path),base_url=BASE,client=("127.0.0.1",1234))
        self.addCleanup(self.client.close)
        token=self.client.get("/api/session").json()["csrf_token"]
        self.headers={"Origin":BASE,"X-CSRF-Token":token}
    def write(self,method,path,body,**kw):
        return self.client.request(method,path,json=body,headers=self.headers,**kw)
    def op(self,**kw):
        return self.write("POST","/api/opportunities",{"company":"Synthetic A","title":"Demo Engineer",**kw})
    def app(self,id=1,**kw):
        return self.write("POST","/api/applications",{"opportunity_id":id,"applied_date":"2027-01-01",**kw})
    def count(self,table):
        with connection(self.path) as db: return db.execute("SELECT count(*) FROM "+table).fetchone()[0]
    def test_empty_and_health(self):
        self.assertEqual(self.client.get("/health").json(),{"status":"ok"})
        self.assertEqual(self.client.get("/api/opportunities").json(),[])
        self.assertEqual(self.client.get("/api/applications").json(),[])
        self.assertEqual(self.count("stage_events"),0)
    def test_opportunity_create_edit_get(self):
        created=self.op(location="Synthetic City",work_mode="remote",notes="Synthetic notes")
        self.assertEqual(created.status_code,201,created.text)
        self.assertNotIn("identity_key",created.json())
        r=self.write("PATCH","/api/opportunities/1",{"title":"Demo Analyst","source_url":"https://example.invalid/jobs/1"})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.client.get("/api/opportunities/1").json()["title"],"Demo Analyst")
    def test_manual_duplicate_unicode_and_whitespace(self):
        self.assertEqual(self.op(company="Ｓynthetic   A").status_code,201)
        self.assertEqual(self.op(company="synthetic a",title="DEMO engineer").status_code,409)
        self.assertEqual(self.op(location="Other").status_code,201)
    def test_url_duplicate(self):
        self.assertEqual(self.op(source_url="https://EXAMPLE.invalid:443/jobs#top").status_code,201)
        self.assertEqual(self.op(source_url="https://example.invalid/jobs").status_code,409)
        self.assertEqual(self.op(source_url="https://example.invalid/jobs/2").status_code,201)
    def test_duplicate_edit_rolls_back(self):
        self.op(); self.op(title="Different")
        r=self.write("PATCH","/api/opportunities/2",{"title":"Demo Engineer"})
        self.assertEqual(r.status_code,409)
        self.assertEqual(self.client.get("/api/opportunities/2").json()["title"],"Different")
    def test_invalid_op_inputs(self):
        for invalid in ({"company":"   "},{"title":"a"*161},{"work_mode":"invalid"},{"source_url":"file:///etc/passwd"},{"source_url":"https://u:p@example.invalid/"},{"source_url":"https://example.invalid:99999"},{"company":"invalid\nvalue"},{"unexpected":True}):
            with self.subTest(invalid=invalid):
                self.assertEqual(self.op(**invalid).status_code,422)
        self.assertEqual(self.count("opportunities"),0)
    def test_invalid_patch(self):
        self.op()
        for body in ({},{"title":None},{"notes":None},{"source_url":"javascript:alert(1)"},{"title":"a\nb"}):
            self.assertEqual(self.write("PATCH","/api/opportunities/1",body).status_code,422,body)
        self.assertEqual(self.client.get("/api/opportunities/1").json()["title"],"Demo Engineer")
    def test_source_can_clear(self):
        self.op(source_url="https://example.invalid")
        self.assertIsNone(self.write("PATCH","/api/opportunities/1",{"source_url":None}).json()["source_url"])
    def test_application_create_and_event(self):
        self.op()
        r=self.app()
        self.assertEqual(r.status_code,201,r.text)
        self.assertEqual(r.json()["stage"],"Applied")
        with connection(self.path) as db:
            e=db.execute("SELECT * FROM stage_events").fetchone()
            self.assertEqual((e["application_id"],e["from_stage"],e["to_stage"]),(1,None,"Applied"))
    def test_application_duplicate(self):
        self.op(); self.app()
        self.assertEqual(self.app().status_code,409)
        self.assertEqual(self.count("applications"),1)
        self.assertEqual(self.count("stage_events"),1)
    def test_nonexistent_application_parent(self):
        self.assertEqual(self.app(2).status_code,404)
        self.assertEqual(self.count("stage_events"),0)
    def test_application_patch_and_no_direct_stage_edit(self):
        self.op(); self.app()
        r=self.write("PATCH","/api/applications/1",{"next_follow_up_date":"2026-12-01","notes":"Synthetic follow-up"})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["next_follow_up_date"],"2026-12-01")
        self.assertEqual(self.write("PATCH","/api/applications/1",{"stage":"Hired"}).status_code,422)
        self.assertEqual(self.write("PATCH","/api/applications/1",{"next_follow_up_date":None}).status_code,200)
        self.assertEqual(self.count("stage_events"),1)
    def test_invalid_dates_and_ids(self):
        self.op()
        for body in ({"applied_date":"2027-02-30"},{"applied_date":123},{"applied_date":"2027-01-01T00:00:00"},{"opportunity_id":True},{"opportunity_id":"1"},{"opportunity_id":2**63}):
            self.assertEqual(self.app(**body).status_code,422)
        self.assertEqual(self.count("applications"),0)
    def test_missing_and_bounds(self):
        for path in ("/api/opportunities/9","/api/applications/9"):
            self.assertEqual(self.client.get(path).status_code,404)
        for path in ("/api/opportunities/0","/api/applications/9223372036854775808","/api/opportunities?limit=0","/api/opportunities?limit=101","/api/applications?offset=-1","/api/applications?stage=Fake"):
            self.assertEqual(self.client.get(path).status_code,422)
    def test_search_filter_pagination(self):
        self.op(company="SYNTHÉTIC",work_mode="remote"); self.op(title="Demo Tester",work_mode="hybrid"); self.op(title="Demo Developer")
        self.assertEqual(len(self.client.get("/api/opportunities",params={"q":"synthétic"}).json()),1)
        self.assertEqual(self.client.get("/api/opportunities?limit=1&offset=1").json()[0]["id"],2)
        self.assertEqual(self.client.get("/api/opportunities?work_mode=remote").json()[0]["id"],1)
        self.assertEqual(self.client.get("/api/opportunities",params={"q":"%' OR 1=1 --"}).json(),[])
        self.app(1); self.app(2)
        self.assertEqual(len(self.client.get("/api/applications?stage=Applied&work_mode=remote").json()),1)
        self.assertEqual(self.client.get("/api/applications?stage=Hired").json(),[])
    def test_atomic_initial_history_rollback(self):
        self.op()
        with connection(self.path,write=True) as db:
            db.execute("CREATE TRIGGER fail_event BEFORE INSERT ON stage_events BEGIN SELECT RAISE(ABORT,'synthetic test'); END")
        self.assertEqual(self.app().status_code,409)
        self.assertEqual(self.count("applications"),0)
        self.assertEqual(self.count("stage_events"),0)
    def test_concurrent_duplicate(self):
        self.op()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            codes=list(pool.map(lambda _:self.app().status_code,range(2)))
        self.assertEqual(sorted(codes),[201,409])
        self.assertEqual(self.count("stage_events"),1)
    def test_restart_persistence(self):
        self.op(); self.app()
        initialize(self.path)
        with TestClient(create_api(self.path),base_url=BASE,client=("127.0.0.1",1234)) as new:
            self.assertEqual(new.get("/api/applications/1").json()["stage"],"Applied")
            self.assertEqual(new.post("/api/opportunities",json={"company":"X","title":"Y"},headers=self.headers).status_code,403)
    def test_host_origin_csrf(self):
        for h in ({"Host":"example.invalid"},{"Origin":"https://example.invalid"},{"Sec-Fetch-Site":"cross-site"}):
            self.assertEqual(self.client.get("/api/session",headers=h).status_code,403)
        for headers in ({},{"Origin":BASE},{"Origin":"https://example.invalid","X-CSRF-Token":self.headers["X-CSRF-Token"]},{"Origin":BASE,"X-CSRF-Token":"incorrect"}):
            self.assertEqual(self.client.post("/api/opportunities",json={"company":"X","title":"Y"},headers=headers).status_code,403)
        self.assertEqual(self.count("opportunities"),0)
    def test_size_content_type_no_delete(self):
        self.assertEqual(self.client.post("/api/opportunities",content="x",headers=self.headers).status_code,415)
        self.assertEqual(self.client.post("/api/opportunities",content=b"x"*32769,headers={**self.headers,"Content-Type":"application/json"}).status_code,413)
        self.assertEqual(self.client.delete("/api/opportunities/1").status_code,405)
    def test_privacy_headers_and_errors(self):
        r=self.op(source_url="INVALID-PRIVATE-MARKER")
        self.assertEqual(r.status_code,422)
        self.assertNotIn("INVALID-PRIVATE-MARKER",r.text)
        self.assertEqual(r.headers["cache-control"],"no-store")
        self.assertEqual(r.headers["x-frame-options"],"DENY")
        self.assertNotIn("access-control-allow-origin",r.headers)
    def test_foreign_keys(self):
        with self.assertRaises(sqlite3.IntegrityError),connection(self.path,write=True) as db:
            db.execute("INSERT INTO stage_events(application_id,to_stage,occurred_at) VALUES(999,'Applied','2027-01-01')")
    def test_storage_permissions(self):
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        os.chmod(self.path,0o644)
        with self.assertRaises(ValueError): create_api(self.path)
    def test_symlink_db(self):
        link=self.path.parent/"link.sqlite3"
        link.symlink_to(self.path)
        with self.assertRaises(ValueError): initialize(link)
    def test_schema_refuses_unknown_version(self):
        with connection(self.path,write=True) as db: db.execute("PRAGMA user_version=2")
        with self.assertRaises(ValueError): initialize(self.path)
    def test_uninitialized(self):
        with self.assertRaises(FileNotFoundError): create_api(self.path.parent/"absent.sqlite")
    def test_non_loopback_client(self):
        with TestClient(create_api(self.path),base_url=BASE,client=("192.0.2.1",1)) as c:
            self.assertEqual(c.get("/health").status_code,403)

if __name__=="__main__": unittest.main()
