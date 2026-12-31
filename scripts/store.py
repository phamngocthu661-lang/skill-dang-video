"""Only this Skill's own state. All timestamps for scheduling use ICT."""

import sqlite3, os, json, sys, time, subprocess, contextlib, re
from pathlib import Path
from datetime import datetime, timezone, timedelta

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data"
ICT = timezone(timedelta(hours=7))


def now():
    return datetime.now(ICT)


def stamp():
    return now().isoformat(timespec="seconds")


def need(cond, msg):
    if not cond:
        raise ValueError(msg)


def db():
    DATA.mkdir(exist_ok=True)
    c = sqlite3.connect(DATA / "state.db", timeout=12, isolation_level=None)
    c.row_factory = sqlite3.Row
    return c


def init():
    with contextlib.closing(db()) as c:
        c.executescript("""
  CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT);
  CREATE TABLE IF NOT EXISTS links(alias TEXT PRIMARY KEY,profile TEXT,channel TEXT UNIQUE,name TEXT,handle TEXT,folder TEXT,kind TEXT,kids TEXT,active INTEGER);
  CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY,alias TEXT,channel TEXT,path TEXT,sha TEXT,title TEXT,meta TEXT,mode TEXT,slot TEXT,state TEXT,vid TEXT DEFAULT '',detail TEXT DEFAULT '',updated TEXT,unique(channel,sha));
  CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,at TEXT,msg TEXT);
  CREATE TABLE IF NOT EXISTS channel_info(
    channel TEXT PRIMARY KEY, display_name TEXT DEFAULT '', topic TEXT DEFAULT '',
    note TEXT DEFAULT '', url TEXT DEFAULT '', artwork INTEGER DEFAULT 0);
  CREATE TABLE IF NOT EXISTS stock_files(
    channel TEXT, sha TEXT,path TEXT,title TEXT,PRIMARY KEY(channel,sha));
  CREATE TABLE IF NOT EXISTS scans(
    channel TEXT PRIMARY KEY,folder TEXT,checked TEXT,error TEXT,invalid INTEGER);
  CREATE TABLE IF NOT EXISTS publications(
    channel TEXT NOT NULL, sha TEXT NOT NULL, alias TEXT, profile TEXT, name TEXT,
    filename TEXT, title TEXT, vid TEXT NOT NULL, visibility TEXT, confirmed_at TEXT,
    PRIMARY KEY(channel,sha), UNIQUE(channel,vid));
  CREATE TABLE IF NOT EXISTS folder_snapshot(
    channel TEXT PRIMARY KEY,folder TEXT NOT NULL, checked TEXT NOT NULL, files TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS yt_cache(
    channel TEXT PRIMARY KEY, checked TEXT NOT NULL, summary TEXT NOT NULL, videos TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS yt_attempts(
    channel TEXT PRIMARY KEY, attempted TEXT NOT NULL, error TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS yt_public_dates(
    channel TEXT,vid TEXT,published TEXT, PRIMARY KEY(channel,vid));
  CREATE INDEX IF NOT EXISTS jobs_alias_state ON jobs(alias,state);
  """)


def rows(sql, *a):
    with contextlib.closing(db()) as c:
        return [dict(x) for x in c.execute(sql, a)]


def run(sql, *a):
    with contextlib.closing(db()) as c:
        return c.execute(sql, a).lastrowid


def put(key, val):
    run(
        "INSERT OR REPLACE INTO settings VALUES(?,?)",
        key,
        json.dumps(val, ensure_ascii=False),
    )


def get(key, default=None):
    r = rows("SELECT v FROM settings WHERE k=?", key)
    return json.loads(r[0]["v"]) if r else default


def log(msg):
    run("INSERT INTO events(at,msg) VALUES(?,?)", stamp(), msg[:500])


def launch(*args):
    opts = (
        dict(creationflags=subprocess.CREATE_NO_WINDOW)
        if os.name == "nt"
        else dict(start_new_session=True)
    )
    return subprocess.Popen(
        [sys.executable, "-B", *map(str, args)],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **opts,
    )


@contextlib.contextmanager
def lock(name, wait=0):
    import msvcrt

    end = time.monotonic() + wait
    with (DATA / (name + ".lock")).open("a+b") as f:
        f.seek(0)
        while True:
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= end:
                    raise BlockingIOError("Đang bận: " + name)
                time.sleep(0.15)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def busy():
    try:
        with lock("queue"):
            return False
    except BlockingIOError:
        return True


IN_PROGRESS = {"CHECKING", "SUBMITTING", "UPLOADING", "SAVING"}


def report(alias="", errors=False, working=None):
    sql = "SELECT id,alias,title,path,mode,slot,state,vid,detail,updated FROM jobs WHERE 1"
    active = busy() if working is None else working
    if errors:
        sql += (
            " AND state IN ('ERROR','REVIEW')"
            if active
            else " AND state IN ('ERROR','REVIEW','SUBMITTING','UPLOADING','SAVING','CHECKING')"
        )
    jobs = rows(
        sql + (" AND alias=?" if alias else "") + " ORDER BY updated DESC,id DESC",
        *([alias] if alias else []),
    )
    for j in jobs:
        j["interrupted"] = not active and j["state"] in IN_PROGRESS
        match = re.search(r"(?<!\d)(\d{1,3})\s*%", j["detail"] or "")
        j["percent"] = (
            int(match[1])
            if j["state"] == "UPLOADING" and match and int(match[1]) <= 100
            else None
        )
    return jobs


def snapshot():
    working = busy()
    from management import inventory, export_warning

    jobs = report(working=working)
    receipts = {
        (r["alias"], r["vid"]) for r in rows("SELECT alias,vid FROM publications")
    }
    for job in jobs:
        job["confirmed"] = (job["alias"], job["vid"]) in receipts
        job["legacy"] = not job["confirmed"] and job["state"] in (
            "PUBLIC",
            "PRIVATE",
            "UNLISTED",
        )

    from youtube_public import cached

    channels = inventory()
    for channel in channels:
        yt = cached(channel["channel"], details=True)
        ids = {
            v["vid"]
            for v in yt.pop("videos")
            if v.get("status") == "public" and v.get("vid")
        }
        channel["yt"] = yt
        for job in jobs:
            if job["alias"] == channel["alias"]:
                job["public_match"] = job["vid"] in ids
    return dict(
        at=stamp(),
        profiles=get("profiles", []),
        connection=get("connection", "Chưa quét"),
        checked=get("checked", ""),
        links=channels,
        alerts=[v for v in channels if v["alert"]],
        history_warning=export_warning(),
        jobs=jobs,
        events=rows("SELECT at,msg FROM events ORDER BY id DESC LIMIT 80"),
        paused=get("paused", False),
        working=working,
    )


def reason(exc):
    if isinstance(
        exc, (ValueError, RuntimeError, BlockingIOError, FileNotFoundError, ImportError)
    ):
        return str(exc)[:320]
    return type(exc).__name__ + " — kiểm tra kết nối và cửa sổ Studio"


def valid_id(s):
    need(re.fullmatch("[A-Za-z0-9_-]{1,100}", s), "ID không hợp lệ")
    return s
