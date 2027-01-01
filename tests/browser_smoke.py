"""Opt-in real Chromium smoke; ephemeral loopback server and synthetic data only."""
import os
from datetime import date, timedelta
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import build_opener, ProxyHandler
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "ui-demo.sqlite3"
        cmd = [sys.executable, "-m", "tracker", "--db", str(path)]
        subprocess.run([*cmd, "init"], cwd=ROOT, check=True, capture_output=True, timeout=10)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        opener = build_opener(ProxyHandler({}))
        with subprocess.Popen([*cmd, "serve", "--port", str(port)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
            try:
                for _ in range(100):
                    if proc.poll() is not None:
                        raise RuntimeError("Local server exited")
                    try:
                        with opener.open(base+"/health", timeout=0.5):
                            break
                    except OSError:
                        time.sleep(.05)
                else:
                    raise RuntimeError("Local server did not start")
                with sync_playwright() as browser_api:
                    browser = browser_api.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM_PATH"))
                    context = browser.new_context(viewport={"width":1240,"height":900}, service_workers="block")
                    external, errors = [], []
                    def boundary(route):
                        if route.request.url.startswith(base+"/"):
                            route.continue_()
                        else:
                            external.append(route.request.url)
                            route.abort()
                    context.route("**/*", boundary)
                    page = context.new_page()
                    page.on("pageerror", lambda err: errors.append(str(err)))
                    def ready():
                        expect(page.locator("#workspace")).to_have_attribute("aria-busy","false")
                    def status(message):
                        expect(page.locator("#notice")).to_contain_text(message)
                        ready()
                    def fill(form, name, value):
                        page.locator(f"#{form} [name={name}]").fill(value)
                    def select(form, name, value):
                        page.locator(f"#{form} [name={name}]").select_option(value)
                    def click(text):
                        page.get_by_role("button", name=text, exact=True).click()
                    page.goto(base+"/")
                    status("Local database connected")
                    expect(page.locator("#records")).to_contain_text("No matching records")
                    expect(page.locator("#metric-total")).to_have_text("0")
                    expect(page.locator("#metric-active")).to_have_text("0")
                    expect(page.locator("#dashboard-date")).to_contain_text("America/Fortaleza")
                    today=date.fromisoformat(context.request.get(base+"/api/dashboard").json()["as_of"])
                    click("+ New opportunity")
                    ready()
                    fill("op-form","company","Synthetic Company")
                    fill("op-form","title","Demo Analyst")
                    fill("op-form","source_url","https://example.invalid/job")
                    fill("op-form","notes","<img src=https://example.invalid/leak> literal")
                    select("op-form","work_mode","remote")
                    click("Save opportunity")
                    status("Opportunity saved.")
                    expect(page.locator("#records")).to_contain_text("Not applied")
                    expect(page.locator("#op-form [name=notes]")).to_have_value("<img src=https://example.invalid/leak> literal")
                    expect(page.locator("img")).to_have_count(0)
                    click("+ New opportunity")
                    ready()
                    fill("op-form","company","Synthetic Company");fill("op-form","title","Demo Analyst")
                    fill("op-form","source_url","https://example.invalid/job")
                    click("Save opportunity")
                    status("Conflict")
                    page.locator("#records .record").first.click()
                    status("Record loaded")
                    fill("op-form","title","Demo Engineer")
                    click("Save opportunity")
                    status("Opportunity saved.")
                    expect(page.locator("#records")).to_contain_text("Demo Engineer")
                    click("Register application")
                    ready()
                    fill("app-form","applied_date","2027-01-01")
                    fill("app-form","next_follow_up_date",today.isoformat())
                    click("Save application")
                    status("Application saved.")
                    expect(page.locator("#records")).to_contain_text("Application recorded")
                    expect(page.locator("#history")).to_contain_text("Initial: Applied")
                    expect(page.locator("#metric-total")).to_have_text("1")
                    expect(page.locator("#metric-active")).to_have_text("1")
                    expect(page.locator("#due-today")).to_have_text("1")
                    page.locator('button[data-due="today"]').click()
                    status("Filters applied")
                    expect(page.locator("#due-filter")).to_have_value("today")
                    expect(page.locator("#records .record")).to_have_count(1)
                    expect(page.locator("#records .due-label")).to_have_text("Due today")
                    page.locator("#records .record").first.click()
                    status("Record loaded")
                    fill("app-form","next_follow_up_date",(today-timedelta(days=1)).isoformat())
                    click("Save application")
                    status("Application saved.")
                    expect(page.locator("#due-overdue")).to_have_text("1")
                    expect(page.locator("#due-today")).to_have_text("0")
                    expect(page.locator("#records")).to_contain_text("No matching records")
                    page.locator('button[data-due="overdue"]').click()
                    status("Filters applied")
                    expect(page.locator("#records .due-label")).to_have_text("Overdue")
                    page.locator("#records .record").first.click()
                    status("Record loaded")
                    fill("app-form","next_follow_up_date",(today+timedelta(days=1)).isoformat())
                    click("Save application")
                    status("Application saved.")
                    expect(page.locator("#due-upcoming")).to_have_text("1")
                    expect(page.locator("#due-overdue")).to_have_text("0")
                    select("transition-form","to_stage","Interview")
                    fill("transition-form","reason","<script>literal</script>")
                    click("Record transition")
                    status("Transition recorded.")
                    expect(page.locator("#current-stage")).to_have_text("Interview")
                    expect(page.locator("#history")).to_contain_text("<script>literal</script>")
                    expect(page.locator("#history script")).to_have_count(0)
                    fill("app-form","next_follow_up_date","")
                    click("Save application")
                    status("Application saved.")
                    expect(page.locator("#history li")).to_have_count(2)
                    expect(page.locator("#due-not_scheduled")).to_have_text("1")
                    expect(page.locator("#due-upcoming")).to_have_text("0")
                    click("Applications")
                    status("Records loaded")
                    page.locator("#stage-filter").select_option("Interview")
                    click("Apply filters")
                    status("Filters applied")
                    expect(page.locator("#records")).to_contain_text("Demo Engineer")
                    page.locator("#stage-filter").select_option("Hired")
                    click("Apply filters")
                    status("Filters applied")
                    expect(page.locator("#records")).to_contain_text("No matching records")
                    page.locator("#stage-filter").select_option("")
                    click("Apply filters")
                    status("Filters applied")
                    page.locator("#records .record").first.click()
                    status("Record loaded")
                    # Competing update from a separate HTTP client in same disposable context.
                    token=context.request.get(base+"/api/session").json()["csrf_token"]
                    app=context.request.get(base+"/api/applications/1").json()
                    result=context.request.post(base+"/api/applications/1/transitions",headers={"Origin":base,"X-CSRF-Token":token},
                        data={"expected_stage":app["stage"],"expected_event_id":app["current_event_id"],"to_stage":"Rejected"})
                    assert result.status==200
                    select("transition-form","to_stage","Offer")
                    click("Record transition")
                    status("Conflict")
                    click("Refresh")
                    status("Records refreshed")
                    expect(page.locator("#current-stage")).to_have_text("Rejected")
                    expect(page.locator("#transition-form")).to_be_hidden()
                    expect(page.locator("#history li")).to_have_count(3)
                    expect(page.locator("#metric-terminal")).to_have_text("1")
                    expect(page.locator("#metric-active")).to_have_text("0")
                    expect(page.locator("#due-not_scheduled")).to_have_text("0")
                    expect(page.locator("#stage-counts")).to_contain_text("Rejected")
                    page.locator('button[data-due="not_scheduled"]').click()
                    status("Filters applied")
                    expect(page.locator("#records")).to_contain_text("No matching records")
                    # Synthetic paging data via API, never the default database.
                    for i in range(22):
                        r=context.request.post(base+"/api/opportunities",headers={"Origin":base,"X-CSRF-Token":token},
                            data={"company":"Synthetic Paging","title":f"Demo {i:02d}"})
                        assert r.status==201
                    click("Opportunities")
                    status("Records loaded")
                    expect(page.locator("#records .record")).to_have_count(20)
                    click("Next")
                    status("Records loaded")
                    expect(page.locator("#records .record")).to_have_count(3)
                    click("Previous")
                    status("Records loaded")
                    fill("filters","q","Demo Engineer")
                    click("Apply filters")
                    status("Filters applied")
                    expect(page.locator("#records .record")).to_have_count(1)
                    page.locator("#records .record").first.click()
                    status("Record loaded")
                    click("Open application")
                    status("Application form ready")
                    expect(page.locator("#current-stage")).to_have_text("Rejected")
                    # A failed report must not leave stale values looking current.
                    def fail_dashboard(route):
                        route.fulfill(status=503,content_type="application/json",body='{"detail":"synthetic failure"}')
                    page.route("**/api/dashboard",fail_dashboard)
                    click("Refresh indicators")
                    expect(page.locator("#dashboard-date")).to_contain_text("Indicators unavailable")
                    expect(page.locator("#dashboard-content")).to_be_hidden()
                    ready()
                    page.unroute("**/api/dashboard",fail_dashboard)
                    click("Refresh indicators")
                    expect(page.locator("#dashboard-content")).to_be_visible()
                    expect(page.locator("#metric-total")).to_have_text("1")
                    ready()
                    page.set_viewport_size({"width":390,"height":844})
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "mobile overflow"
                    page.set_viewport_size({"width":1240,"height":900})
                    assert not page.evaluate("localStorage.length || sessionStorage.length"), "browser persistence"
                    if os.environ.get("SMOKE_SCREENSHOT"):
                        page.screenshot(path=os.environ["SMOKE_SCREENSHOT"], full_page=True)
                    assert external==[], f"External requests: {external}"
                    assert errors==[], f"Browser errors: {errors}"
                    context.close(); browser.close()
                print("Browser smoke passed: CRUD, filters, paging, history, conflict, dashboard, due-state, error recovery, mobile, privacy.")
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=5)


if __name__=="__main__":
    main()
