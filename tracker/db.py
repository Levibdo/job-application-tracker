"""Private SQLite storage, explicitly initialized; no seed and no implicit migrations."""
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import stat

SCHEMA = (
    """CREATE TABLE opportunities (
    id INTEGER PRIMARY KEY, company TEXT NOT NULL, title TEXT NOT NULL,
    source_url TEXT, location TEXT NOT NULL, work_mode TEXT NOT NULL CHECK(work_mode IN ('onsite','hybrid','remote','unspecified')),
    employment_type TEXT NOT NULL CHECK(employment_type IN ('internship','full-time','part-time','contract','other','unspecified')),
    notes TEXT NOT NULL, identity_key TEXT NOT NULL UNIQUE,
    search_company TEXT NOT NULL, search_title TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    """CREATE TABLE applications (
    id INTEGER PRIMARY KEY, opportunity_id INTEGER NOT NULL UNIQUE REFERENCES opportunities(id),
    stage TEXT NOT NULL CHECK(stage IN ('Applied','Screening','Assessment','Interview','Offer','Hired','Rejected','Withdrawn')),
    applied_date TEXT NOT NULL, next_follow_up_date TEXT, notes TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    """CREATE TABLE stage_events (
    id INTEGER PRIMARY KEY, application_id INTEGER NOT NULL REFERENCES applications(id),
    from_stage TEXT CHECK(from_stage IN ('Applied','Screening','Assessment','Interview','Offer','Hired','Rejected','Withdrawn')),
    to_stage TEXT NOT NULL CHECK(to_stage IN ('Applied','Screening','Assessment','Interview','Offer','Hired','Rejected','Withdrawn')),
    reason TEXT, occurred_at TEXT NOT NULL)""",
    "CREATE INDEX stage_event_order ON stage_events(application_id, occurred_at, id)",
    "CREATE INDEX application_stage ON applications(stage)",
)

def default_path() -> Path:
    return Path.home() / ".local/share/job-application-tracker/tracker.sqlite3"

def _private(path: Path, kind: str):
    s = path.lstat()
    valid = stat.S_ISDIR(s.st_mode) if kind == "dir" else stat.S_ISREG(s.st_mode) and s.st_nlink == 1
    required = 0o700 if kind == "dir" else 0o600
    if not valid or s.st_uid != os.getuid() or stat.S_IMODE(s.st_mode) != required:
        raise ValueError("unsafe database directory or file permissions")

def checked_path(path: Path, *, create=False) -> Path:
    path = Path(os.path.abspath(path))
    # Reject symlink ancestors; never chmod an existing directory or file.
    for p in reversed(path.parent.parents):
        if p.is_symlink():
            raise ValueError("symlink ancestor")
    if create:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    _private(path.parent, "dir")
    if create and not path.exists() and not path.is_symlink():
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            os.close(fd)
        except FileExistsError:
            pass
    _private(path, "file")
    for suffix in ("-journal", "-wal", "-shm"):
        side = Path(str(path) + suffix)
        try:
            _private(side, "file")
        except FileNotFoundError:
            pass
    return path

@contextmanager
def connection(path: Path, *, write=False, initialize=False):
    path = checked_path(path, create=initialize)
    db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=2, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=2000")
        if write:
            db.execute("BEGIN IMMEDIATE")
        if not initialize and db.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("unsupported database schema; initialize first")
        yield db
        if write:
            db.commit()
    except BaseException:
        if db.in_transaction:
            db.rollback()
        raise
    finally:
        db.close()

def initialize(path: Path):
    with connection(path, write=True, initialize=True) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 1:
            return
        if version != 0 or db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone():
            raise ValueError("unsupported database schema")
        for sql in SCHEMA:
            db.execute(sql)
        db.execute("PRAGMA user_version=1")
