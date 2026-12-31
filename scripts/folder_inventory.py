"""Local file census only. Never write to any video, job, link or publication."""

import csv
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import os
import json
import re
import stat
import unicodedata
import store as st

EXT = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi"}
_cache = {}
FINAL = ("PRIVATE", "PUBLIC", "UNLISTED")
PENDING = (
    "DRAFT",
    "SCHEDULED",
    "QUEUED",
    "CHECKING",
    "SUBMITTING",
    "UPLOADING",
    "SAVING",
    "ERROR",
)
LABELS = {
    "PUBLIC": "Công khai",
    "PRIVATE": "Riêng tư",
    "UNLISTED": "Không công khai",
    "DRAFT": "Nháp",
    "SCHEDULED": "Đã hẹn giờ",
    "OVERDUE": "Đã qua giờ hẹn",
    "QUEUED": "Đã xếp hàng",
    "ERROR": "Lỗi trước khi gửi",
    "READY": "Sẵn sàng",
    "REVIEW": "Cần đối chiếu",
    "SKIPPED": "Đã bỏ qua",
    "ARCHIVE": "Lịch sử cũ",
    "DUPLICATE": "Bản trùng",
    "CONFLICT": "Trùng tên hoặc tiêu đề",
    "CHANGED": "Tệp đã thay đổi",
    "INVALID": "Tệp cần kiểm tra",
    "ARCHIVED_FILE": "Trong da_dang",
    "OLD": "Đã đăng theo lịch sử cũ",
    "COPY": "Trùng với da_dang",
    "CSV": "Chỉ có trong CSV",
    "CHECKING": "Đang kiểm tra",
    "SUBMITTING": "Đang gửi",
    "UPLOADING": "Đang tải",
    "SAVING": "Đang lưu",
    "UNCONFIRMED": "Chờ xác minh",
}


def norm(s):
    return unicodedata.normalize("NFC", s or "").strip().casefold()


def paths(root):
    def fail(exc):
        raise exc

    def real(p):
        s = p.lstat()
        return not (
            stat.S_ISLNK(s.st_mode)
            or getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        )

    files = []
    for directory, dirs, names in os.walk(root, onerror=fail, followlinks=False):
        base = Path(directory)
        dirs[:] = [d for d in dirs if real(base / d)]
        for name in names:
            p = base / name
            if (
                p.suffix.lower() in EXT
                and real(p)
                and p.is_file()
                and p.resolve(strict=True).is_relative_to(root)
            ):
                files.append(p)
    return sorted(
        files,
        key=lambda p: [
            int(t) if t.isdigit() else norm(t) for t in re.split(r"(\d+)", str(p))
        ],
    )


def identity(p):
    s = p.stat()
    return (str(p), s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino)


def csv_only(channel):
    """CSV is an export. A standalone match warrants review, never a confirmed upload."""
    import management as mg

    f = st.DATA / mg.CSV_FILE
    if not f.is_file() or st.get("history_dirty", False):
        return set()
    try:
        with f.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream)
            if next(reader, [])[:2] != ["ID kênh", "SHA-256"]:
                return set()
            return {
                r[1].lower()
                for r in reader
                if len(r) == 10
                and r[0] == channel
                and re.fullmatch("[a-fA-F0-9]{64}", r[1])
                and r[8] in FINAL
            }
    except (OSError, csv.Error, UnicodeError):
        return set()


def collect(link, force, hash_file, metadata):
    st.need(link["folder"], "Chưa gắn thư mục")
    root = Path(link["folder"]).resolve(strict=True)
    st.need(root.is_dir() and norm(root.name) != "da_dang", "Kiểm tra thư mục gốc")
    cid = link["channel"]
    cache_key = (cid, str(root))
    previous = {} if force else _cache.get(cache_key, {})
    current = {}
    items = []
    csv_hashes = csv_only(cid)
    for p in paths(root):
        rel = p.relative_to(root)
        archived = any(norm(a) == "da_dang" for a in rel.parts[:-1])
        item = dict(
            path=str(p),
            relative=str(rel),
            name=p.name,
            archive=archived,
            sha="",
            title="",
            problem="",
            csv=False,
        )
        first = identity(p)
        try:
            st.need(first[1] > 0, "Video rỗng")
            digest = previous.get(first) or hash_file(p)
            if identity(p) != first:
                raise OSError("Tệp đang thay đổi, hãy quét lại")
            item.update(sha=digest, csv=digest in csv_hashes)
            current[first] = digest
            if not archived:
                for side in [p.with_suffix(".json"), p.parent / "DANG_YOUTUBE.txt"]:
                    st.need(
                        not side.is_symlink() and side.resolve().is_relative_to(root),
                        "Thông tin đi kèm trỏ ra ngoài thư mục",
                    )
                item["title"] = metadata(p)["title"]
        except (ValueError, UnicodeError, RecursionError) as exc:
            item["problem"] = str(exc)[:180]
        items.append(item)
    _cache[cache_key] = current
    return items


def report_extras(link, force, hash_file, metadata):
    """Only explicitly selected sibling batches, tied to the original channel folder."""
    root = Path(link["folder"])
    config = st.get("report_days", {}).get(link["channel"], {})
    if config.get("folder") != str(root) or not re.fullmatch(
        r"VIDEO_\d{2}_\d{2}_\d{4}", root.parent.name
    ):
        return []
    result = []
    for name in dict.fromkeys(config.get("batches", [])):
        if name == root.parent.name or not re.fullmatch(
            r"VIDEO_\d{2}_\d{2}_\d{4}", name
        ):
            continue
        extra = root.parents[1] / name / root.name
        try:
            for d in [extra.parent, extra]:
                st.need(
                    not d.is_symlink()
                    and not (
                        getattr(d.lstat(), "st_file_attributes", 0)
                        & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    ),
                    "Thư mục chuyển hướng",
                )
            st.need(extra.resolve(strict=True) == extra, "Kiểm tra đường dẫn bổ sung")
            rows = collect(dict(link, folder=str(extra)), force, hash_file, metadata)
            for x in rows:
                x.update(supplemental=True, batch=name)
            result.extend(rows)
        except (ValueError, OSError, RuntimeError) as exc:
            result.append(dict(extra_error=f"{name} · {str(exc)[:160]}"))
    return result


def overdue(slot):
    if not slot:
        return False
    try:
        due = datetime.fromisoformat(slot)
        if due.tzinfo is None:
            due = due.replace(tzinfo=st.ICT)
        return due <= st.now()
    except (TypeError, ValueError):
        return True


def classify(channel, items, details=False):
    warnings = [x["extra_error"] for x in items if "extra_error" in x]
    items = [x for x in items if "extra_error" not in x]
    jobs = st.rows(
        "SELECT sha,title,path,state,vid,slot,detail,id FROM jobs WHERE channel=?",
        channel,
    )
    pubs = st.rows(
        "SELECT sha,title,filename path,visibility state,vid,confirmed_at FROM publications WHERE channel=?",
        channel,
    )
    seen_jobs = {r["sha"]: r for r in jobs if r["sha"]}
    receipts = {r["sha"]: r for r in pubs}
    dates = {
        r["vid"]: r["published"]
        for r in st.rows(
            "SELECT vid,published FROM yt_public_dates WHERE channel=?", channel
        )
    }
    # A public ID is useful even when the provider returns no exact timestamp.
    from youtube_public import cached

    public_ids = {
        v["vid"]
        for v in cached(channel, details=True)["videos"]
        if v.get("status") == "public"
        and re.fullmatch("[A-Za-z0-9_-]{11}", v.get("vid") or "")
    }
    historic_paths = {
        norm(j["path"]): j for j in jobs if j["vid"] in public_ids and j["path"]
    }
    names, titles = defaultdict(set), defaultdict(set)
    for r in jobs + pubs:
        if r["state"] in ("READY", "STALE", "SKIPPED", "ERROR"):
            continue
        if r["path"]:
            names[norm(Path(r["path"]).name)].add(r["sha"])
        if r["title"]:
            titles[norm(r["title"])].add(r["sha"])
    archived = {
        x["sha"]
        for x in items
        if x["archive"] and x["sha"] and not x.get("supplemental")
    }
    groups = {"posted": [], "unpublished": [], "review": []}
    candidates = []

    def mark(x, group, state, note=""):
        x.update(group=group, status=state, label=LABELS.get(state, state), note=note)

    for x in items:
        h = x["sha"]
        j = seen_jobs.get(h, {})
        p = receipts.get(h, {})
        status = j.get("state")
        vid = p.get("vid") or j.get("vid") or ""
        published = dates.get(vid) if vid else None
        x.update(
            vid=vid,
            job_id=j.get("id"),
            published_at=published,
            confirmed_at=p.get("confirmed_at"),
            slot=j.get("slot") if status == "SCHEDULED" else None,
        )
        prior = historic_paths.get(norm(x["path"]))
        if x.get("supplemental"):
            mark(
                x,
                "supplemental",
                "EXTRA",
                x["problem"] or "Chỉ thống kê · ngoài thư mục đăng",
            )
            x["label"] = "Tệp bổ sung" if not x["problem"] else "Kiểm tra tệp bổ sung"
        elif not h:
            mark(x, "review", "INVALID", x["problem"])
        elif p:
            mark(x, "posted", p["state"], "Studio đã xác nhận")
        elif (published or vid in public_ids) and status not in (
            "READY",
            "STALE",
            "SKIPPED",
            "ERROR",
        ):
            mark(x, "posted", "PUBLIC", "ID khớp dữ liệu công khai đã lưu")
        elif prior and prior["sha"] != h:
            x["prior_vid"] = prior["vid"]
            mark(
                x,
                "review",
                "CHANGED",
                "Bản cũ đã công khai. Nội dung tệp hiện tại khác bản đã đăng.",
            )
        elif status in FINAL:
            mark(x, "review", "OLD", "Chưa xác minh lại · " + LABELS[status])
        elif status in ("REVIEW", "ARCHIVE"):
            mark(x, "review", status, j["detail"])
        elif x["archive"]:
            mark(x, "review", "ARCHIVED_FILE", "Thiếu xác nhận cho nội dung này")
        elif h in archived:
            mark(x, "review", "COPY", "Đã có bản cùng nội dung trong da_dang")
        elif x["csv"]:
            mark(x, "review", "CSV", "Thiếu xác nhận trong SQLite")
        elif status == "SCHEDULED" and overdue(x["slot"]):
            mark(
                x,
                "review",
                "OVERDUE",
                "Chưa có xác nhận công khai. Kiểm tra thông số kênh để đối chiếu.",
            )
        elif status in PENDING:
            mark(x, "unpublished", status, j["detail"])
        elif status == "SKIPPED":
            note = j["detail"] or ""
            if names[norm(x["name"])] - {h}:
                note = "Tệp trùng tên với lịch sử nhưng đã đổi nội dung. " + note
            mark(x, "review", "SKIPPED", note)
        elif x["problem"]:
            mark(x, "review", "INVALID", x["problem"])
        elif names[norm(x["name"])] - {h}:
            mark(x, "review", "CHANGED", "Cùng tên với tệp cũ nhưng khác nội dung")
        elif titles[norm(x["title"])] - {h}:
            mark(x, "review", "CONFLICT", "Tiêu đề đã được sử dụng")
        else:
            candidates.append(x)
    fresh_names, fresh_titles = defaultdict(set), defaultdict(set)
    for x in candidates:
        fresh_names[norm(x["name"])].add(x["sha"])
        fresh_titles[norm(x["title"])].add(x["sha"])
    ready = {}
    for x in candidates:
        h = x["sha"]
        if (
            len(fresh_names[norm(x["name"])]) > 1
            or len(fresh_titles[norm(x["title"])]) > 1
        ):
            mark(x, "review", "CONFLICT", "Nhiều nội dung mới có cùng tên hoặc tiêu đề")
        elif h in ready:
            mark(x, "review", "DUPLICATE", ready[h]["relative"])
        else:
            mark(x, "unpublished", "READY")
            ready[h] = x
    for x in items:
        groups.setdefault(x["group"], []).append(x)
    counts = dict(
        files_total=len(items),
        files_extra=len(groups.get("supplemental", [])),
        extra_errors=warnings,
        files_posted=len(groups["posted"]),
        files_unpublished=len(groups["unpublished"]),
        files_review=len(groups["review"]),
        remaining=len(ready),
        invalid=len(groups["review"]),
    )
    if details:
        counts["groups"] = groups
    return counts, [(h, x["path"], x["title"]) for h, x in ready.items()]


def scan(link, force, hash_file, metadata):
    import management as mg

    try:
        items = collect(link, force, hash_file, metadata)
        items.extend(report_extras(link, force, hash_file, metadata))
        raw = json.dumps(items, ensure_ascii=False)
        stats, supply = classify(link["channel"], items)
        mg.scanned(link, supply, invalid=stats["invalid"], observations=raw)
    except (ValueError, OSError, RuntimeError) as exc:
        mg.scanned(link, [], error=str(exc)[:240])


def attach(links, details=False):
    if not links:
        return
    snapshots = {
        r["channel"]: r
        for r in st.rows(
            "SELECT * FROM folder_snapshot"
            + (" WHERE channel=?" if len(links) == 1 else ""),
            *([links[0]["channel"]] if len(links) == 1 else []),
        )
    }
    for l in links:
        l.update(
            files_total=None,
            files_extra=None,
            extra_errors=[],
            files_posted=None,
            files_unpublished=None,
            files_review=None,
        )
        snap = snapshots.get(l["channel"])
        if (
            l["active"]
            and not l["scan_error"]
            and l["folder"]
            and snap
            and snap["folder"] == l["folder"]
            and snap["checked"] == l["checked"]
        ):
            stats, _ = classify(l["channel"], json.loads(snap["files"]), details)
            l.update(stats)
        elif l["active"]:
            l["remaining"] = None


def refresh(aliases=None):
    import management as mg
    import queue_jobs as q

    from youtube_public import expire_cache

    expire_cache()
    available = {r["alias"] for r in st.rows("SELECT alias FROM links WHERE active=1")}
    selected = list(dict.fromkeys(aliases or sorted(available)))
    st.need(set(selected) <= available, "Kiểm tra mã kênh và trạng thái kích hoạt")
    output = []
    for alias in selected:
        q.refresh_stock(alias, force=True)
        row = mg.inventory(alias, details=True)[0]
        if row["alert"]:
            st.log(mg.warning(row))
        if row["scan_error"]:
            st.log(alias + " · " + row["scan_error"])
        output.append(row)
    return output
