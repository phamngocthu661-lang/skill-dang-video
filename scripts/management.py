"""Channel display metadata, verified publications and read-only stock summaries."""

import contextlib
import csv
import os
import re
import sqlite3
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import store as st

ALERT = "Sắp hết video – cần tạo thêm"
FINAL = ("PRIVATE", "UNLISTED", "PUBLIC")
CSV_FILE = "lich_su_dang.csv"
FIELDS = (
    "channel",
    "sha",
    "alias",
    "profile",
    "name",
    "filename",
    "title",
    "vid",
    "visibility",
    "confirmed_at",
)


def info(alias):
    data = st.rows(
        """SELECT l.*,coalesce(nullif(i.display_name,''),l.name) AS display_name,
      coalesce(i.note,'') note, coalesce(i.topic,'') topic, coalesce(i.url,'') url,
      coalesce(i.artwork,0) artwork FROM links l LEFT JOIN channel_info i USING(channel)
      WHERE l.alias=?""",
        alias,
    )
    st.need(data, "Không tìm thấy mã kênh " + alias)
    return data[0]


def edit_info(args):
    link = info(args.alias)
    st.need(link["profile"] == args.profile, "Profile không khớp mã kênh")
    updates = {
        field: getattr(args, field)
        for field in ("display_name", "topic", "note", "url")
        if getattr(args, field) is not None
    }
    st.need(updates, "Cần ít nhất một trường để cập nhật")
    for key, val in updates.items():
        val = val.strip()
        st.need(
            len(val)
            <= {"display_name": 120, "topic": 240, "note": 1000, "url": 500}[key]
            and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", val),
            "Dữ liệu quá dài hoặc có ký tự điều khiển",
        )
        if key == "url" and val:
            u = urlsplit(val)
            st.need(
                u.scheme == "https"
                and u.netloc.lower()
                in ("www.youtube.com", "youtube.com", "m.youtube.com")
                and not re.search(r"[\s\\]", val)
                and re.fullmatch(
                    r"/(?:@[^/?#]+|channel/UC[A-Za-z0-9_-]{22}|(?:c|user)/[^/?#]+)/?",
                    u.path,
                ),
                "Cần đường dẫn HTTPS của kênh YouTube",
            )
            if u.path.startswith("/channel/"):
                st.need(
                    u.path.strip("/").split("/")[-1] == link["channel"],
                    "ID trong link không khớp",
                )
        link[key] = val
    st.run(
        """INSERT INTO channel_info(channel,display_name,topic,note,url) VALUES(?,?,?,?,?)
          ON CONFLICT(channel) DO UPDATE SET display_name=excluded.display_name,
          topic=excluded.topic,note=excluded.note,url=excluded.url""",
        *(link[k] for k in ("channel", "display_name", "topic", "note", "url")),
    )
    st.log(args.alias + " · Cập nhật thông tin hiển thị")
    return info(args.alias)


def scanned(link, items, error="", invalid=0, observations=None):
    with contextlib.closing(st.db()) as c:
        c.execute("BEGIN IMMEDIATE")
        checked = st.stamp()
        c.execute("DELETE FROM folder_snapshot WHERE channel=?", (link["channel"],))
        if observations is not None and not error:
            c.execute(
                "INSERT INTO folder_snapshot VALUES(?,?,?,?)",
                (link["channel"], link["folder"], checked, observations),
            )
        c.execute("DELETE FROM stock_files WHERE channel=?", (link["channel"],))
        c.executemany(
            "INSERT INTO stock_files VALUES(?,?,?,?)",
            [(link["channel"], h, path, title) for h, path, title in items],
        )
        c.execute(
            "INSERT OR REPLACE INTO scans VALUES(?,?,?,?,?)",
            (link["channel"], link["folder"], checked, error, invalid),
        )
        c.commit()


def warning(row):
    return f"{row['alert']} · {row['alias']} · {row['display_name']} · còn {row['remaining']} video"


def inventory(alias=None, details=False):
    sql = """WITH supply AS (
        SELECT f.channel,COUNT(*) AS n FROM stock_files f
        LEFT JOIN jobs j ON j.channel=f.channel AND j.sha=f.sha
        LEFT JOIN publications p ON p.channel=f.channel AND p.sha=f.sha
        WHERE p.vid IS NULL AND (j.id IS NULL OR j.state IN ('READY','STALE'))
        GROUP BY f.channel
    ), stats AS (
        SELECT j.channel,

        SUM(j.state='SCHEDULED') scheduled,
        SUM(j.state='DRAFT') drafts,
        SUM(j.state IN ('PUBLIC','PRIVATE','UNLISTED') AND p.vid IS NULL) imported,
        SUM(j.state='ARCHIVE') archived,
        SUM(j.state IN ('ERROR','REVIEW')) errors,
        SUM(j.state='QUEUED') queued
        FROM jobs j LEFT JOIN publications p ON p.channel=j.channel AND p.sha=j.sha
        GROUP BY j.channel)
      SELECT l.*,coalesce(nullif(i.display_name,''),l.name) display_name,
        coalesce(i.topic,'') topic,coalesce(i.note,'') note,coalesce(i.url,'') url,coalesce(i.artwork,0) artwork,
        s.checked,s.error scan_error,s.invalid,
        (SELECT count(*) FROM publications p WHERE p.channel=l.channel) posted,
        coalesce(t.imported,0) imported,coalesce(t.archived,0) archived,
        coalesce(t.drafts,0) drafts,coalesce(t.scheduled,0) scheduled,
        coalesce(t.queued,0) queued,coalesce(t.errors,0) errors,
        CASE WHEN l.active=1 AND l.folder<>'' AND s.checked IS NOT NULL AND s.error=''
          THEN coalesce(supply.n,0) END remaining
      FROM links l LEFT JOIN channel_info i USING(channel) LEFT JOIN stats t USING(channel) LEFT JOIN supply USING(channel)
      LEFT JOIN scans s ON s.channel=l.channel AND s.folder=l.folder
    """
    result = st.rows(
        sql + (" WHERE l.alias=?" if alias else "") + " ORDER BY l.active DESC,l.alias",
        *([alias] if alias else []),
    )
    from folder_inventory import attach

    attach(result, details)
    for row in result:
        n = row["remaining"]
        row["alert"] = ALERT if n is not None and n <= 3 else ""
        row["level"] = (
            "unknown"
            if n is None
            else "empty"
            if n == 0
            else "low"
            if n <= 3
            else "normal"
        )
    return result


def stock(alias=None):
    channels = [r for r in inventory(alias) if r["active"]]
    return dict(
        alerts=[r for r in channels if r["alert"]],
        unchecked=[r for r in channels if r["remaining"] is None],
        checked=sum(r["remaining"] is not None for r in channels),
    )


def recorded(channel, sha):
    return st.rows(
        "SELECT vid,visibility,confirmed_at FROM publications WHERE channel=? AND sha=?",
        channel,
        sha,
    )


def check_new(j):
    st.need(
        not recorded(j["channel"], j["sha"]),
        "Đã đăng video này trên kênh · " + j["alias"],
    )


def record(c, job, vid, mode, when):
    st.need(
        vid
        and re.fullmatch(r"[A-Za-z0-9_-]{11}", vid)
        and re.fullmatch("[a-fA-F0-9]{64}", job["sha"] or ""),
        "Thiếu ID video hoặc mã nội dung hợp lệ",
    )
    old = c.execute(
        "SELECT vid FROM publications WHERE channel=? AND sha=?",
        (job["channel"], job["sha"]),
    ).fetchone()
    if old:
        st.need(old["vid"] == vid, "Nội dung đã gắn với video khác")
        return
    c.execute(
        "INSERT INTO publications VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            job["channel"],
            job["sha"],
            job["alias"],
            job["profile"],
            job["display_name"],
            Path(job["path"]).name,
            job["title"],
            vid,
            mode,
            when,
        ),
    )
    c.execute("INSERT OR REPLACE INTO settings VALUES('history_dirty','true')")


def export_warning():
    return (
        "Lịch sử đã lưu trong SQLite. Đóng CSV nếu đang mở rồi chạy lại lệnh trạng thái."
        if st.get("history_dirty", False)
        else ""
    )


def csv_cell(v):
    s = str(v or "")
    return (
        "'" + s
        if s.lstrip().startswith(("=", "+", "-", "@"))
        or s.startswith(("\t", "\r", "\n"))
        else s
    )


def export_history(force=False):
    """The database is authoritative. CSV failure never rolls back a confirmed job."""
    path = st.DATA / CSV_FILE
    tmp = None
    try:
        if not force and path.exists() and not st.get("history_dirty", False):
            return True
        with contextlib.closing(st.db()) as c:
            c.execute("BEGIN IMMEDIATE")
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8-sig", newline="", dir=st.DATA, delete=False
            ) as f:
                tmp = Path(f.name)
                w = csv.writer(f)
                w.writerow(
                    [
                        "ID kênh",
                        "SHA-256",
                        "Mã kênh",
                        "Profile",
                        "Tên kênh",
                        "Tên tệp",
                        "Tiêu đề",
                        "ID YouTube",
                        "Hiển thị",
                        "Giờ xác nhận UTC+7",
                    ]
                )
                for row in c.execute(
                    "SELECT * FROM publications ORDER BY confirmed_at,channel,vid"
                ):
                    w.writerow([csv_cell(row[k]) for k in FIELDS])
            os.replace(tmp, path)
            c.execute("INSERT OR REPLACE INTO settings VALUES('history_dirty','false')")
            c.commit()
        return True
    except (OSError, sqlite3.Error, UnicodeError):
        with contextlib.suppress(sqlite3.Error, OSError):
            st.put("history_dirty", True)
            st.log(export_warning())
        return False
    finally:
        if tmp:
            with contextlib.suppress(OSError):
                tmp.unlink(missing_ok=True)


JOB_QUERY = """SELECT j.*,l.profile,coalesce(nullif(i.display_name,''),l.name) display_name
    FROM jobs j JOIN links l ON j.channel=l.channel AND j.alias=l.alias
    LEFT JOIN channel_info i ON j.channel=i.channel """


def upgrade():
    """Only recover entries carrying the exact success marker from the previous version."""
    if not st.get("history_v1"):
        with contextlib.closing(st.db()) as c:
            c.execute("BEGIN IMMEDIATE")
            for row in c.execute(
                JOB_QUERY
                + """WHERE j.state IN ('PUBLIC','PRIVATE','UNLISTED')
                AND j.detail='Đã xác minh trong Studio · ' || j.vid AND length(j.sha)=64"""
            ):
                record(c, row, row["vid"], row["state"], row["updated"])
            c.execute("INSERT OR REPLACE INTO settings VALUES('history_v1','true')")
            c.commit()
    export_history()


def change(i, state, msg, vid):
    when = st.stamp()
    with contextlib.closing(st.db()) as c:
        c.execute("BEGIN IMMEDIATE")
        job = c.execute(JOB_QUERY + "WHERE j.id=?", (i,)).fetchone()
        st.need(job, "Không tìm thấy video hoặc kênh")
        if state in FINAL:
            record(c, job, vid or job["vid"], state, when)
        else:
            st.need(
                not c.execute(
                    "SELECT 1 FROM publications WHERE channel=? AND sha=?",
                    (job["channel"], job["sha"]),
                ).fetchone(),
                "Không thể đổi trạng thái video đã đăng",
            )
        if state in FINAL or state == "DRAFT":
            c.execute(
                "UPDATE jobs SET state=?,mode=?,slot='',detail=?,updated=?,vid=COALESCE(?,vid) WHERE id=?",
                (state, state, msg, when, vid, i),
            )
        else:
            c.execute(
                "UPDATE jobs SET state=?,detail=?,updated=?,vid=COALESCE(?,vid) WHERE id=?",
                (state, msg, when, vid, i),
            )
        c.execute(
            "INSERT INTO events(at,msg) VALUES(?,?)",
            (when, f"{job['alias']} · #{i} · {state} · {msg}"[:500]),
        )
        c.commit()
    if state in FINAL:
        export_history()
