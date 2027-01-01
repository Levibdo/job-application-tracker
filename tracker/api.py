"""Loopback-only API. No CORS, external fetches or automatic seed."""
from pathlib import Path
import secrets
import sqlite3
from typing import Annotated
from fastapi import FastAPI, Query, Path as PathParam, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse
from pydantic import ValidationError
from starlette.datastructures import Headers, MutableHeaders
from . import service as svc
from .db import connection
from .calendar import DEFAULT_ZONE, LocalCalendar, utc_now
from .domain import Opportunity, OpportunityPatch, Application, ApplicationPatch, WorkMode, Stage, StageTransition, TRANSITIONS, DueState

MAX_BODY=32768
SECURITY={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
          "X-Frame-Options":"DENY","Referrer-Policy":"no-referrer",
          "Cross-Origin-Resource-Policy":"same-origin",
          "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"}

class Guard:
    def __init__(self,app,host,token):
        self.app=app; self.host=host; self.origin="http://"+host; self.token=token

    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":
            await self.app(scope,receive,send); return
        headers=Headers(scope=scope)
        async def secured_send(message):
            if message["type"]=="http.response.start":
                h=MutableHeaders(scope=message)
                for k,v in SECURITY.items(): h[k]=v
            await send(message)
        async def reject(status,detail):
            await JSONResponse({"detail":detail},status_code=status)(scope,receive,secured_send)
        if headers.getlist("host") != [self.host] or (scope.get("client") or ("",0))[0] != "127.0.0.1":
            return await reject(403,"Local access only")
        origins=headers.getlist("origin")
        if origins and origins != [self.origin]:
            return await reject(403,"Invalid origin")
        if headers.get("sec-fetch-site") in {"cross-site","same-site"}:
            return await reject(403,"Invalid request context")
        if scope["method"] not in {"GET","HEAD","POST","PATCH"}:
            return await reject(405,"Method not allowed")
        if scope["method"] in {"POST","PATCH"}:
            if origins != [self.origin] or len(headers.getlist("x-csrf-token"))!=1 or not secrets.compare_digest(headers.get("x-csrf-token","").encode(),self.token.encode()):
                return await reject(403,"Request verification failed")
            if headers.getlist("content-type") != ["application/json"]:
                return await reject(415,"Expected application/json")
            body=bytearray()
            while True:
                msg=await receive()
                if msg["type"]=="http.disconnect": return
                body.extend(msg.get("body",b""))
                if len(body)>MAX_BODY: return await reject(413,"Request too large")
                if not msg.get("more_body",False): break
            delivered=False
            async def replay():
                nonlocal delivered
                if not delivered:
                    delivered=True
                    return {"type":"http.request","body":bytes(body),"more_body":False}
                return await receive()
            return await self.app(scope,replay,secured_send)
        await self.app(scope,receive,secured_send)

ID=Annotated[int,PathParam(gt=0,le=2**63-1)]
Limit=Annotated[int,Query(ge=1,le=100)]
Offset=Annotated[int,Query(ge=0,le=100000)]
Search=Annotated[str,Query(max_length=160)]

def create_api(path: Path, *, port=18010, timezone=DEFAULT_ZONE, clock=utc_now):
    if not isinstance(port,int) or not 1024<=port<=65535:
        raise ValueError("invalid port")
    calendar=LocalCalendar(timezone,clock)
    with connection(path) as db: db.execute("SELECT 1")
    token=secrets.token_urlsafe(32)
    app=FastAPI(title="Job Application Tracker",docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(Guard,host=f"127.0.0.1:{port}",token=token)
    def error(status,detail):
        return JSONResponse({"detail":detail},status_code=status,headers=SECURITY)
    @app.exception_handler(RequestValidationError)
    @app.exception_handler(ValidationError)
    async def validation_error(request,exc): return error(422,"Invalid input")
    @app.exception_handler(svc.Missing)
    async def missing(request,exc): return error(404,"Record not found")
    @app.exception_handler(svc.Conflict)
    async def conflict(request,exc): return error(409,"Conflicting record")
    @app.exception_handler(sqlite3.Error)
    @app.exception_handler(OSError)
    @app.exception_handler(ValueError)
    async def unavailable(request,exc): return error(503,"Storage unavailable")
    static = Path(__file__).resolve().parent / "static"
    @app.get("/")
    def index():
        return FileResponse(static / "index.html", media_type="text/html")
    @app.get("/app.css")
    def stylesheet():
        return FileResponse(static / "app.css", media_type="text/css")
    @app.get("/app.js")
    def javascript():
        return FileResponse(static / "app.js", media_type="text/javascript")
    @app.get("/api/stages")
    def stages():
        return {stage.value: sorted(target.value for target in targets)
                for stage, targets in TRANSITIONS.items()}
    @app.get("/health")
    def health():
        with connection(path) as db: db.execute("SELECT 1")
        return {"status":"ok"}
    @app.get("/api/session")
    def session(): return {"csrf_token":token}
    @app.get("/api/opportunities")
    def opportunities(q:Search="",work_mode:WorkMode|None=None,limit:Limit=50,offset:Offset=0):
        return svc.list_rows(path,query=q,work_mode=work_mode,limit=limit,offset=offset)
    @app.get("/api/opportunities/{id}")
    def get_op(id:ID):
        with connection(path) as db: return svc.opportunity(db,id)
    @app.post("/api/opportunities",status_code=201)
    def create_opportun(model:Opportunity): return svc.create_op(path,model)
    @app.patch("/api/opportunities/{id}")
    def patch_op(id:ID,model:OpportunityPatch):
        changes=model.model_dump(mode="json",exclude_unset=True)
        if not changes: raise HTTPException(422,"Empty update")
        return svc.edit_op(path,id,changes)
    @app.get("/api/dashboard")
    def dashboard():
        return svc.dashboard(path,calendar.today(),calendar.zone.key)
    @app.get("/api/applications")
    def applications(q:Search="",work_mode:WorkMode|None=None,stage:Stage|None=None,
                     due_state:DueState|None=None,limit:Limit=50,offset:Offset=0):
        return svc.list_rows(path,applications=True,query=q,work_mode=work_mode,stage=stage,
                             due_state=due_state,today=calendar.today(),limit=limit,offset=offset)
    @app.get("/api/applications/{id}")
    def get_app(id:ID):
        with connection(path) as db: return svc.application(db,id)
    @app.post("/api/applications",status_code=201)
    def create_application(model:Application): return svc.create_app(path,model)
    @app.patch("/api/applications/{id}")
    def patch_app(id:ID,model:ApplicationPatch):
        changes=model.model_dump(mode="json",exclude_unset=True)
        if not changes: raise HTTPException(422,"Empty update")
        return svc.edit_app(path,id,changes)
    @app.post("/api/applications/{id}/transitions")
    def transition(id:ID,model:StageTransition):
        return svc.transition(path,id,model)
    @app.get("/api/applications/{id}/history")
    def history(id:ID,limit:Limit=50,offset:Offset=0):
        return svc.history(path,id,limit=limit,offset=offset)
    return app
