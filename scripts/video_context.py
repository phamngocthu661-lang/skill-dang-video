"""Resolve a script by channel + YouTube video ID and verified media digest."""

import re, sqlite3, contextlib, json
from pathlib import Path
import queue_jobs as video
import store as st
import community_store as cs
from store import need


def context(l, vid):
    need(re.fullmatch("[A-Za-z0-9_-]{11}", vid), "Sai Video ID")
    cid = l["channel"]
    p = cs.root() / "video_context" / cid / vid / "manifest.json"
    with contextlib.closing(
        sqlite3.connect((st.DATA / "state.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        rows = list(
            db.execute(
                "select sha,path from jobs where channel=? and vid=?", (cid, vid)
            )
        )
        pub = list(
            db.execute(
                "select sha,filename from publications where channel=? and vid=?",
                (cid, vid),
            )
        )
        if not rows and pub:
            hits = [
                x
                for x in db.execute(
                    "select sha,path from jobs where channel=? and sha=?",
                    (cid, pub[0][0]),
                )
            ]
            rows = hits
        need(
            len(rows) == 1 and (not pub or pub[0][0] == rows[0][0]),
            "Không có một tệp duy nhất khớp ID kênh và video",
        )
        sha, s = rows[0]
        days = db.execute("select v from settings where k='report_days'").fetchone()
        extra = json.loads(days[0]).get(cid, {}) if days else {}
    root = Path(l["folder"]).resolve()
    roots = [root]
    if extra.get("folder") == l["folder"]:
        roots.extend(
            (root.parents[1] / d / root.name).resolve()
            for d in extra.get("batches", [])
            if re.fullmatch(r"VIDEO_\d{2}_\d{2}_\d{4}", d)
        )
    file = Path(s).resolve()
    need(
        file.is_file() and any(file.is_relative_to(f) for f in roots),
        "Video bị chuyển hoặc ngoài thư mục kênh",
    )
    folder = file.parent
    need(
        len(list(folder.glob("*.mp4"))) == 1 and video.sha(file) == sha,
        "MP4 đã đổi hoặc có nhiều bản trong cùng thư mục",
    )
    side = folder / "LOI_KE.txt"
    master = root.parents[1] / "KICH_BAN" / root.name / folder.name / "LOI_KE.txt"

    def read_script(path, base):
        need(
            path.resolve().is_relative_to(base.resolve())
            and path.is_file()
            and path.stat().st_size < 180000,
            "Không tìm được lời kể đúng tập",
        )
        return cs.text(path.read_text("utf-8-sig"), 60000)

    script = read_script(side, folder)
    if master.is_file():
        need(
            cs.norm(script)
            == cs.norm(read_script(master, root.parents[1] / "KICH_BAN" / root.name)),
            "Hai bản lời kể khác nhau",
        )
    else:
        need(False, "Chưa có bản kịch bản đối chiếu")
    data = dict(
        channel=cid,
        vid=vid,
        sha=sha,
        script_sha=cs.digest(script),
        script=script,
        episode=folder.name,
        verified_at=st.stamp(),
    )
    if p.is_file():
        record = json.loads(p.read_text("utf8"))
        need(
            all(
                record.get(k) == value
                for k, value in data.items()
                if k != "verified_at"
            ),
            "Tệp gốc hoặc bản lời kể lưu đã đổi, chờ đối chiếu",
        )
        return record
    cs.atomic(p, cs.encode(data))
    return data


def resolve(l, vid, cache):
    if vid not in cache:
        try:
            cache[vid] = context(l, vid)
        except (ValueError, KeyError, OSError, sqlite3.Error) as e:
            cache[vid] = dict(error=str(e)[:200])
    return cache[vid]
