from store import (
    ROOT,
    HERE,
    now,
    need,
    stamp,
    db,
    rows,
    run,
    put,
    get,
    log,
    launch,
    busy,
    lock,
    valid_id,
    ICT,
    json,
    re,
    contextlib,
    Path,
    datetime,
    timedelta,
)
import hashlib, random, os
import management as mg
import gpm
from human_actions import canonical


def normal_meta(d):
    result = dict(
        title=canonical(d["title"]),
        description=canonical(d["description"]),
        tags=[canonical(t).strip() for t in d["tags"]],
    )

    if "studio_details" in d:
        options = d["studio_details"]
        allowed = {
            "paid_promotion": False, "altered_content": False,
            "language": "Tiếng Việt", "location": "Việt Nam",
        }
        need(isinstance(options, dict) and options,
             "studio_details cần là một đối tượng có nội dung")
        for key, value in options.items():
            need(key in allowed and type(value) is type(allowed[key])
                 and value == allowed[key],
                 "Tùy chọn Studio chưa hỗ trợ, cần kiểm tra " + str(key))
        result["studio_details"] = dict(options)
    return result


def link(alias):
    r = rows("SELECT * FROM links WHERE alias=?", alias)
    need(r, "Mã kênh chưa gắn")
    return r[0]


def bind(a):
    valid_id(a.alias)
    if a.disable:
        link(a.alias)
        need(
            not rows("SELECT id FROM jobs WHERE alias=? AND state='QUEUED'", a.alias),
            "Hãy hủy hàng chờ trước",
        )
        run("UPDATE links SET active=0 WHERE alias=?", a.alias)
        return link(a.alias)
    need(
        a.folder and a.profile and a.channel and a.name and a.handle,
        "Cần folder, profile, ID, tên và @handle kênh",
    )
    folder = Path(a.folder).resolve(strict=True)
    need(folder.is_dir() and not folder.is_relative_to(ROOT), "Thư mục không hợp lệ")
    need(
        re.fullmatch(r"UC[A-Za-z0-9_-]{22}", a.channel)
        and re.fullmatch(r"@\S+", a.handle),
        "ID kênh hoặc handle sai",
    )
    if a.profile.startswith("chrome:"):
        need(
            re.fullmatch("chrome:(Default|Profile [0-9]+)", a.profile),
            "Sai tên profile Chrome",
        )
    else:
        a.profile = gpm.Client().resolve(a.profile)["id"]
    prev = rows("SELECT * FROM links WHERE alias=? OR channel=?", a.alias, a.channel)
    if prev:
        old = prev[0]
        need(
            len(prev) == 1 and old["channel"] == a.channel and old["alias"] == a.alias,
            "Dùng mã kênh và ID đã gắn",
        )
        need(old["profile"] == a.profile or a.replace, "Đổi profile cần --replace")
        need(
            not rows("SELECT id FROM jobs WHERE alias=? AND state='QUEUED'", a.alias),
            "Còn video đang xếp hàng",
        )
    run(
        "INSERT OR REPLACE INTO links VALUES(?,?,?,?,?,?,?,?,1)",
        a.alias,
        a.profile,
        a.channel,
        a.name.strip(),
        a.handle,
        str(folder),
        a.kind,
        a.kids,
    )
    if prev and Path(old["folder"]) != folder:
        run(
            "UPDATE jobs SET state='STALE', detail='Đã đổi thư mục',updated=? WHERE alias=? AND state='READY'",
            stamp(),
            a.alias,
        )
    warnings = []
    for other in rows(
        "SELECT alias,folder FROM links WHERE active=1 AND alias<>?", a.alias
    ):
        other_path = Path(other["folder"]).resolve()
        if other_path.is_relative_to(folder) or folder.is_relative_to(other_path):
            warnings.append("Thư mục trùng hoặc lồng với " + other["alias"])
    log("Đã gắn " + a.alias + " · " + a.name)
    for message in warnings:
        log(a.alias + " · " + message)
    return dict(**link(a.alias), warnings=warnings, studio_verified=False)


def sha(p):
    with p.open("rb") as h:
        return hashlib.file_digest(h, "sha256").hexdigest()


def metadata(p):
    d = {"title": p.stem.replace("_", " "), "description": "", "tags": []}
    side = p.with_suffix(".json")
    if side.is_file():
        obj = json.loads(side.read_text("utf-8-sig"))
        need(isinstance(obj, dict), "JSON video cần là một đối tượng")
        for key in (*d, "studio_details"):
            if key in obj:
                d[key] = obj[key]
    elif (p.parent / "DANG_YOUTUBE.txt").is_file():
        need(
            len(video_files(p.parent, False)) == 1,
            "Có nhiều video chung DANG_YOUTUBE.txt, hãy dùng JSON riêng",
        )
        text = (p.parent / "DANG_YOUTUBE.txt").read_text("utf-8-sig")
        parts = re.split(
            r"(?im)^[ \t]*(TIÊU ĐỀ|MÔ TẢ|HASHTAG|TAGS|THẺ|TỪ KHÓA|TỪ KHOÁ)[ \t]*:?[ \t]*$", text
        )
        tag_keys = ("TAGS", "THẺ", "TỪ KHÓA", "TỪ KHOÁ")
        need(sum(k.upper() in tag_keys for k in parts[1::2]) <= 1,
             "Chỉ dùng một mục thẻ trong DANG_YOUTUBE.txt")
        values = {k.upper(): v.strip() for k, v in zip(parts[1::2], parts[2::2])}
        need(values.get("TIÊU ĐỀ"), "Thiếu TIÊU ĐỀ trong DANG_YOUTUBE.txt")
        d["title"] = values["TIÊU ĐỀ"]
        d["description"] = "\n\n".join(
            filter(None, [values.get("MÔ TẢ"), values.get("HASHTAG")])
        )
        d["tags"] = [
            s.strip()
            for s in next((values[k] for k in tag_keys if k in values), "").split(",")
            if s.strip()
        ]
    if isinstance(d["title"], str):
        d["title"] = canonical(d["title"])
    if isinstance(d["description"], str):
        d["description"] = canonical(d["description"])
    if isinstance(d["tags"], list):
        d["tags"] = [
            canonical(t).strip() if isinstance(t, str) else t for t in d["tags"]
        ]
    need(
        isinstance(d["title"], str)
        and 0 < len(d["title"].strip()) <= 100
        and "\n" not in d["title"]
        and isinstance(d["description"], str)
        and len(d["description"]) <= 5000,
        "Kiểm tra tiêu đề hoặc mô tả",
    )
    need(
        isinstance(d["tags"], list)
        and all(
            isinstance(t, str) and t.strip() and "," not in t and "\n" not in t
            for t in d["tags"]
        )
        and len(",".join(d["tags"])) <= 500,
        "Thẻ cần là danh sách, tối đa 500 ký tự",
    )
    d["title"] = d["title"].strip()
    d["description"] = d["description"].strip().replace("\r\n", "\n")
    return normal_meta(d)


def video_files(folder, recursive=True):
    def fail(exc):
        raise exc

    root = folder.resolve(strict=True)
    need(
        root.is_dir() and root.name.casefold() != "da_dang",
        "Thư mục không thể dùng để đăng",
    )
    paths = []
    for directory, dirs, names in os.walk(root, onerror=fail):
        dirs[:] = [
            d
            for d in dirs
            if d.casefold() != "da_dang"
            and not (Path(directory) / d).is_symlink()
            and not getattr(Path(directory) / d, "is_junction", lambda: False)()
        ]
        for name in names:
            p = Path(directory) / name
            if (
                p.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi")
                and not p.is_symlink()
                and p.resolve().is_relative_to(root)
            ):
                paths.append(p)
        if not recursive:
            break
    return sorted(
        paths,
        key=lambda p: [
            int(t) if t.isdigit() else t.casefold() for t in re.split(r"(\d+)", str(p))
        ],
    )


def refresh_stock(alias, force=False):
    from folder_inventory import scan as stock_scan

    with lock("count_" + valid_id(link(alias)["channel"]), 120):
        row = link(alias)
        if not row["active"]:
            return
        stock_scan(row, force, sha, metadata)
        return mg.inventory(alias)[0]


def refresh_all(alias=None, force=False):
    if alias:
        need(link(alias)["active"], "Kênh chưa kích hoạt")
    links = (
        [link(alias)]
        if alias
        else rows("SELECT * FROM links WHERE active=1 ORDER BY alias")
    )
    for l in links:
        prev = mg.inventory(l["alias"])[0]
        r = refresh_stock(l["alias"], force)
        if r and r["alert"] and prev["remaining"] != r["remaining"]:
            log(mg.warning(r))
        if r and r["scan_error"] and r["scan_error"] != prev["scan_error"]:
            log(l["alias"] + " · " + r["scan_error"])
    return mg.stock(alias)


def scan(alias):
    r = link(alias)
    folder = Path(r["folder"])
    need(
        r["active"] and r["folder"] and folder.is_dir(),
        "Kiểm tra liên kết và đường dẫn thư mục " + alias,
    )
    result = []
    seen_hashes = {}
    paths = video_files(folder)
    active_paths = {str(p): p for p in paths}
    for old in rows("SELECT id,path FROM jobs WHERE alias=? AND state='READY'", alias):
        if old["path"] not in active_paths:
            change(old["id"], "STALE", "Không còn tệp trong thư mục")
    for p in paths:
        try:
            record = scan_one(alias, r, p, seen_hashes)
        except (OSError, ValueError, UnicodeError) as exc:
            record = dict(file=p.name, state="INVALID_FILE", detail=str(exc)[:180])
            run(
                "UPDATE jobs SET state='STALE',detail=?,updated=? WHERE alias=? AND path=? AND state='READY'",
                record["detail"],
                stamp(),
                alias,
                str(p),
            )
        result.append(record)
        if record["state"] in ("DUPLICATE_TITLE", "DUPLICATE_FILENAME"):
            run(
                "UPDATE jobs SET state='STALE',detail=?,updated=? WHERE alias=? AND path=? AND state='READY'",
                record["state"],
                stamp(),
                alias,
                str(p),
            )
        if record["state"].startswith("DUPLICATE") or record["state"] == "INVALID_FILE":
            log(f"{alias} · {p.name} · {record['state']} " + record.get("detail", ""))
    row = refresh_stock(alias, force=True)
    log(f"Quét {alias} · {len(result)} tệp")
    if row and row["alert"]:
        log(mg.warning(row))
    return result


def scan_one(alias, r, p, seen_hashes):
    need(p.stat().st_size, "Video rỗng " + p.name)
    h = sha(p)
    run(
        "UPDATE jobs SET state='STALE',detail='Nội dung tệp đã thay đổi',updated=? WHERE alias=? AND path=? AND sha<>? AND state='READY'",
        stamp(),
        alias,
        str(p),
        h,
    )
    if h in seen_hashes:
        return dict(file=p.name, state="DUPLICATE_CONTENT", original=seen_hashes[h])
    past = mg.recorded(r["channel"], h)
    if past:
        seen_hashes[h] = p.name
        return dict(file=p.name, state="DUPLICATE_PUBLISHED", **past[0])
    found = rows(
        "SELECT id,state,title FROM jobs WHERE channel=? AND sha=?", r["channel"], h
    )
    if found and found[0]["state"] not in ("READY", "STALE"):
        seen_hashes[h] = p.name
        return dict(**found[0], file=p.name, existing=True)
    d = metadata(p)
    seen_hashes[h] = p.name
    conflicts = rows(
        "SELECT id,path FROM jobs WHERE channel=? AND sha<>? AND state NOT IN ('READY','ERROR','SKIPPED','STALE')",
        r["channel"],
        h,
    )
    same = next(
        (
            x
            for x in conflicts
            if x["path"] and Path(x["path"]).name.casefold() == p.name.casefold()
        ),
        None,
    )
    if same:
        return dict(id=same["id"], file=p.name, state="DUPLICATE_FILENAME")
    old = rows(
        "SELECT id FROM jobs WHERE channel=? AND title=? AND sha<>? AND state NOT IN ('READY','ERROR','SKIPPED','STALE')",
        r["channel"],
        d["title"],
        h,
    )
    if old:
        return dict(id=old[0]["id"], file=p.name, state="DUPLICATE_TITLE")
    payload = (str(p), d["title"], json.dumps(d, ensure_ascii=False), stamp())
    if found:
        jid = found[0]["id"]
        run(
            "UPDATE jobs SET path=?,title=?,meta=?,updated=?,state='READY',detail='' WHERE id=? AND state IN ('READY','STALE')",
            *payload,
            jid,
        )
    else:
        jid = run(
            "INSERT INTO jobs(alias,channel,sha,path,title,meta,updated,state,mode,slot) VALUES(?,?,?,?,?,?,?,'READY','DRAFT','')",
            alias,
            r["channel"],
            h,
            *payload,
        )
    return dict(id=jid, file=p.name, state="READY", **d)


def after_confirmation(alias):
    # Publication is already durable. Failure to recount never changes its result.
    try:
        row = refresh_stock(alias)
        if row and row["alert"]:
            log(mg.warning(row))
        if row and row["scan_error"]:
            log(alias + " · " + row["scan_error"])
    except Exception as exc:
        log(alias + " · Chưa kiểm tra lại được thư mục · " + str(exc)[:180])


def job(i):
    q = rows("SELECT * FROM jobs WHERE id=?", i)
    need(q, "Không tìm thấy video #" + str(i))
    return q[0]


def plan(a):
    need(not busy(), "Đang chạy lô khác")
    ids = a.ids
    need(len(ids) == len(set(ids)), "ID bị lặp")
    mode = a.mode
    need((mode == "SCHEDULED") == bool(a.at), "Hẹn giờ cần --at và mode scheduled")
    t = datetime.strptime(a.at, "%Y-%m-%d %H:%M").replace(tzinfo=ICT) if a.at else None
    if t:
        need(
            t > now() + timedelta(minutes=2),
            "Giờ hẹn phải sau hiện tại ít nhất 2 phút, UTC+7",
        )
    lo, hi = a.gap
    need(1 <= lo <= hi <= 1440, "Khoảng cách không hợp lệ")
    result = []
    for i in ids:
        j = job(i)
        l = link(j["alias"])
        mg.check_new(j)
        allowed = ["READY"] + (["DRAFT"] if mode != "DRAFT" else [])
        need(
            j["state"] in allowed and l["channel"] == j["channel"] and l["active"],
            "Không thể chạy #" + str(i) + " · " + j["state"] + " hoặc kênh chưa chọn",
        )
        need(
            l["kids"] in ("yes", "no"),
            "Hãy chỉ định --kids yes/no khi gắn kênh " + l["alias"],
        )
        if j["state"] == "READY":
            seen = rows(
                "SELECT path,title,sha FROM jobs WHERE channel=? AND id<>? AND state NOT IN ('ERROR','SKIPPED','STALE')",
                j["channel"],
                i,
            )
            need(
                not any(
                    x["sha"] == j["sha"]
                    or x["title"].casefold() == j["title"].casefold()
                    or (
                        x["path"]
                        and Path(x["path"]).name.casefold()
                        == Path(j["path"]).name.casefold()
                    )
                    for x in seen
                ),
                "Trùng tệp hoặc tiêu đề đã ghi nhận",
            )
        if j["state"] == "DRAFT":
            need(
                j["vid"] and j["meta"] != "{}", "Nháp cũ cần xác minh lại trong Studio"
            )
        else:
            p = Path(j["path"])
            need(
                p.is_file()
                and not p.is_symlink()
                and "da_dang" not in [part.casefold() for part in p.parts]
                and p.resolve().is_relative_to(Path(l["folder"]).resolve())
                and sha(p) == j["sha"]
                and metadata(p) == normal_meta(json.loads(j["meta"])),
                "Tệp đã đổi, hãy quét lại",
            )
        result.append(
            dict(
                id=i,
                alias=l["alias"],
                profile=l["profile"],
                title=j["title"],
                mode=mode,
                slot=t.isoformat(timespec="minutes") if t else "",
                from_state=j["state"],
            )
        )
        if t:
            t += timedelta(minutes=random.SystemRandom().randint(lo, hi))
    if not a.execute:
        return dict(preview=result)
    need(
        not rows("SELECT id FROM jobs WHERE state='QUEUED'"),
        "Còn hàng chờ. Hãy tiếp tục hoặc hủy trước",
    )
    with contextlib.closing(db()) as c:
        c.execute("BEGIN IMMEDIATE")
        for r in result:
            need(
                c.execute(
                    "UPDATE jobs SET state='QUEUED',mode=?,slot=?,detail='',updated=? WHERE id=? AND state=?",
                    (mode, r["slot"], stamp(), r["id"], r["from_state"]),
                ).rowcount
                == 1,
                "Trạng thái đã đổi",
            )
        c.commit()
    put("order", ids)
    log("Xếp hàng " + str(ids) + " · " + mode)
    return dict(plan=result, worker=start())


def start():
    need(not busy(), "Đang chạy")
    need(rows("SELECT id FROM jobs WHERE state='QUEUED'"), "Không có video đang chờ")
    put("paused", False)
    return launch(HERE / "worker.py").pid


def change(i, state, msg, vid=None):
    mg.change(i, state, msg, vid)


def control(a):
    if a.resume:
        if busy():
            put("paused", False)
        else:
            start()
        log("Đã yêu cầu tiếp tục")
    elif a.cancel:
        put("paused", True)
        run(
            "UPDATE jobs SET state=CASE WHEN vid='' THEN 'READY' ELSE 'DRAFT' END,mode='DRAFT',slot='',updated=? WHERE state='QUEUED'",
            stamp(),
        )
        log("Đã hủy phần chưa bắt đầu")
    else:
        put("paused", True)
        log("Tạm dừng trước video tiếp theo")
    return dict(
        paused=get("paused"),
        working=busy(),
        queued=len(rows("SELECT id FROM jobs WHERE state='QUEUED'")),
    )
