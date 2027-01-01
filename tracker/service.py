"""Business operations; parameterized SQL and atomic writes."""
from datetime import date, datetime, timezone
from pathlib import Path
import sqlite3
from .db import connection
from .domain import Opportunity, Application, StageTransition, TRANSITIONS, Stage, DueState, TERMINAL_STAGES, identity, normalize

class Missing(Exception): pass
class Conflict(Exception): pass

O_FIELDS = ("company","title","source_url","location","work_mode","employment_type","notes")
A_FIELDS = ("opportunity_id","applied_date","next_follow_up_date","notes")
O_SELECT = "o.id,o.company,o.title,o.source_url,o.location,o.work_mode,o.employment_type,o.notes,o.created_at,o.updated_at,(SELECT a.id FROM applications a WHERE a.opportunity_id=o.id) AS application_id"
A_SELECT = "a.id,a.opportunity_id,a.stage,a.applied_date,a.next_follow_up_date,a.notes,a.created_at,a.updated_at,o.company,o.title,o.work_mode,(SELECT max(e.id) FROM stage_events e WHERE e.application_id=a.id) AS current_event_id"

def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")

def one(db, sql, args):
    row = db.execute(sql, args).fetchone()
    if row is None:
        raise Missing
    return dict(row)

def opportunity(db, id):
    return one(db, f"SELECT {O_SELECT} FROM opportunities o WHERE o.id=?", (id,))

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

def _classified(today: date):
    """One SQL classification shared by filtered rows and aggregate counts.

    ISO calendar dates sort lexically; terminal rows are never due.
    Every value, including the local date, is bound as a parameter.
    """
    if type(today) is not date:
        raise ValueError("a calendar date is required")
    day = today.isoformat()
    terminal_slots = ",".join("?" for _ in TERMINAL_STAGES)
    cte = f"""WITH classified AS (
        SELECT a.*, CASE
            WHEN a.stage IN ({terminal_slots}) THEN 'terminal'
            WHEN a.next_follow_up_date IS NULL THEN 'not_scheduled'
            WHEN a.next_follow_up_date < ? THEN 'overdue'
            WHEN a.next_follow_up_date = ? THEN 'today'
            ELSE 'upcoming'
        END AS due_state
        FROM applications a
    ) """
    return cte, [*TERMINAL_STAGES, day, day]


def list_rows(path, *, applications=False, query="", work_mode=None, stage=None,
              due_state=None, today=None, limit=50, offset=0):
    conditions=[]; params=[]
    if query:
        q=normalize(query)
        conditions.append("(instr(o.search_company,?)>0 OR instr(o.search_title,?)>0)")
        params.extend((q,q))
    if work_mode:
        conditions.append("o.work_mode=?"); params.append(work_mode)
    if stage:
        conditions.append("a.stage=?"); params.append(stage)
    if due_state:
        conditions.append("a.due_state=?"); params.append(due_state)
    where=" WHERE "+" AND ".join(conditions) if conditions else ""
    if applications:
        cte, date_params = _classified(today)
        source="classified a JOIN opportunities o ON o.id=a.opportunity_id"
        columns=A_SELECT+",a.due_state,? AS due_as_of"
        order="a.id"
        params=[*date_params,today.isoformat(),*params]
    else:
        cte=""
        source="opportunities o"
        columns=O_SELECT
        order="o.id"
    with connection(path) as db:
        return [dict(row) for row in db.execute(f"{cte}SELECT {columns} FROM {source}{where} ORDER BY {order} DESC LIMIT ? OFFSET ?",(*params,limit,offset))]


def dashboard(path: Path, today: date, zone: str):
    """One read-only SQL statement gives a consistent database snapshot."""
    cte, params = _classified(today)
    stages = {stage.value: 0 for stage in Stage}
    due = {state.value: 0 for state in DueState}
    terminal = 0
    with connection(path) as db:
        rows = db.execute(cte + """SELECT stage,due_state,count(*) AS n
                                  FROM classified GROUP BY stage,due_state""", params)
        for row in rows:
            stages[row["stage"]] += row["n"]
            if row["due_state"] == "terminal":
                terminal += row["n"]
            else:
                due[row["due_state"]] += row["n"]
    return {
        "as_of": today.isoformat(), "timezone": zone,
        "total_applications": sum(stages.values()),
        "active_applications": sum(due.values()), "terminal_applications": terminal,
        "stage_counts": stages, "due_counts": due,
    }


def transition(path: Path, id: int, model: StageTransition):
    """Compare stage AND event revision inside the same write transaction."""
    try:
        with connection(path, write=True) as db:
            old = application(db, id)
            if (old["stage"] != model.expected_stage
                or old["current_event_id"] != model.expected_event_id
                or model.to_stage not in TRANSITIONS[Stage(old["stage"])]):
                raise Conflict
            latest = one(db, "SELECT occurred_at FROM stage_events WHERE id=? AND application_id=?",
                         (old["current_event_id"], id))
            # Keep timeline order even if the machine clock moves backwards.
            stamp = max(now(), latest["occurred_at"], old["updated_at"])
            changed = db.execute(
                "UPDATE applications SET stage=?,updated_at=? WHERE id=? AND stage=?",
                (model.to_stage, stamp, id, model.expected_stage),
            )
            if changed.rowcount != 1:
                raise Conflict
            db.execute(
                """INSERT INTO stage_events(application_id,from_stage,to_stage,reason,occurred_at)
                   VALUES(?,?,?,?,?)""",
                (id, old["stage"], model.to_stage, model.reason, stamp),
            )
            return application(db, id)
    except sqlite3.IntegrityError:
        raise Conflict from None


def history(path: Path, id: int, *, limit=50, offset=0):
    with connection(path) as db:
        application(db, id)
        return [dict(row) for row in db.execute(
            """SELECT id,application_id,from_stage,to_stage,reason,occurred_at
               FROM stage_events WHERE application_id=?
               ORDER BY occurred_at, id LIMIT ? OFFSET ?""", (id, limit, offset))]
