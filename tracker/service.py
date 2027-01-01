"""Business operations; parameterized SQL and atomic writes."""
from datetime import datetime, timezone
from pathlib import Path
from pydantic import ValidationError
import sqlite3
from .db import connection
from .domain import Opportunity, Application, identity, normalize

class Missing(Exception): pass
class Conflict(Exception): pass

O_FIELDS = ("company","title","source_url","location","work_mode","employment_type","notes")
A_FIELDS = ("opportunity_id","applied_date","next_follow_up_date","notes")
O_SELECT = "id,company,title,source_url,location,work_mode,employment_type,notes,created_at,updated_at"
A_SELECT = "a.id,a.opportunity_id,a.stage,a.applied_date,a.next_follow_up_date,a.notes,a.created_at,a.updated_at,o.company,o.title,o.work_mode"

def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")

def one(db, sql, args):
    row = db.execute(sql, args).fetchone()
    if row is None:
        raise Missing
    return dict(row)

def opportunity(db, id):
    return one(db, f"SELECT {O_SELECT} FROM opportunities WHERE id=?", (id,))

def application(db, id):
    return one(db, f"SELECT {A_SELECT} FROM applications a JOIN opportunities o ON o.id=a.opportunity_id WHERE a.id=?", (id,))

def create_op(path: Path, model: Opportunity):
    o=model.model_dump(mode="json")
    stamp=now()
    try:
        with connection(path, write=True) as db:
            cur=db.execute("""INSERT INTO opportunities(company,title,source_url,location,work_mode,employment_type,notes,identity_key,search_company,search_title,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (*[o[x] for x in O_FIELDS],identity(o),normalize(o["company"]),normalize(o["title"]),stamp,stamp))
            return opportunity(db,cur.lastrowid)
    except sqlite3.IntegrityError:
        raise Conflict from None

def edit_op(path,id,changes):
    try:
        with connection(path, write=True) as db:
            old=opportunity(db,id)
            o=Opportunity.model_validate({**{k:old[k] for k in O_FIELDS},**changes}).model_dump(mode="json")
            db.execute("""UPDATE opportunities SET company=?,title=?,source_url=?,location=?,work_mode=?,employment_type=?,notes=?,identity_key=?,search_company=?,search_title=?,updated_at=? WHERE id=?""",
                (*[o[x] for x in O_FIELDS],identity(o),normalize(o["company"]),normalize(o["title"]),now(),id))
            return opportunity(db,id)
    except sqlite3.IntegrityError:
        raise Conflict from None

def create_app(path,model: Application):
    a=model.model_dump(mode="json")
    stamp=now()
    try:
        with connection(path,write=True) as db:
            opportunity(db,a["opportunity_id"])
            cur=db.execute("INSERT INTO applications(opportunity_id,applied_date,next_follow_up_date,notes,stage,created_at,updated_at) VALUES(?,?,?,?,'Applied',?,?)",
                (*[a[x] for x in A_FIELDS],stamp,stamp))
            id=cur.lastrowid
            db.execute("INSERT INTO stage_events(application_id,from_stage,to_stage,occurred_at) VALUES(?,NULL,'Applied',?)",(id,stamp))
            return application(db,id)
    except sqlite3.IntegrityError:
        raise Conflict from None

def edit_app(path,id,changes):
    with connection(path,write=True) as db:
        old=application(db,id)
        a=Application.model_validate({**{k:old[k] for k in A_FIELDS},**changes}).model_dump(mode="json")
        db.execute("UPDATE applications SET applied_date=?,next_follow_up_date=?,notes=?,updated_at=? WHERE id=?",
            (a["applied_date"],a["next_follow_up_date"],a["notes"],now(),id))
        return application(db,id)

def list_rows(path, *, applications=False, query="", work_mode=None, stage=None, limit=50, offset=0):
    conditions=[]; params=[]
    if query:
        q=normalize(query)
        conditions.append("(instr(o.search_company,?)>0 OR instr(o.search_title,?)>0)")
        params.extend((q,q))
    if work_mode:
        conditions.append("o.work_mode=?"); params.append(work_mode)
    if stage:
        conditions.append("a.stage=?"); params.append(stage)
    where=" WHERE "+" AND ".join(conditions) if conditions else ""
    source="applications a JOIN opportunities o ON o.id=a.opportunity_id" if applications else "opportunities o"
    columns=A_SELECT if applications else O_SELECT
    order="a.id" if applications else "o.id"
    with connection(path) as db:
        return [dict(row) for row in db.execute(f"SELECT {columns} FROM {source}{where} ORDER BY {order} DESC LIMIT ? OFFSET ?",(*params,limit,offset))]
