"""Import immutable UTF-8 JSONL batches. A preview does not open a browser."""

from datetime import datetime, timedelta
from pathlib import Path
import json, hashlib, re
import community_store as cs, community_worker as worker, channel_agent
from store import need, now, stamp, ICT


def image_hash(p):
    need(
        p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
        and p.is_file()
        and 0 < p.stat().st_size <= 16 * 1024 * 1024,
        "Kiểm tra file ảnh JPG/PNG/WebP",
    )
    data = p.read_bytes()
    need(
        data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n"))
        or data[:4] == b"RIFF"
        and data[8:12] == b"WEBP",
        "Ảnh không hợp lệ",
    )
    return hashlib.sha256(data).hexdigest()


def validate(obj, l, base):
    need(
        isinstance(obj, dict)
        and not set(obj) - {"id", "alias", "text", "image", "at", "status"},
        "Sai cột dữ liệu",
    )
    need(
        obj.get("alias") == l["alias"] and obj.get("status", "cho_dang") == "cho_dang",
        "Sai mã kênh hoặc trạng thái đầu vào",
    )
    code = cs.safe_id(obj["id"])
    body = cs.text(obj["text"], 1500)
    need("[NỘI DUNG" not in body, "Hãy thay nội dung mẫu")
    slot = datetime.strptime(obj["at"], "%Y-%m-%d %H:%M").replace(tzinfo=ICT)
    need(slot > now() + timedelta(minutes=2), "Giờ phải ở tương lai theo UTC+7")
    image = obj.get("image") or ""
    sha = ""
    if image:
        p = Path(image)
        need(
            not p.is_absolute() and not p.drive and not p.root,
            "Đường ảnh phải tương đối",
        )
        p = (base / p).resolve()
        need(p.is_relative_to(base), "Ảnh ngoài thư mục nhập")
        sha = image_hash(p)
        image = str(p)
    return dict(
        id=code,
        body=body,
        image=image,
        image_sha=sha,
        at=slot.isoformat(timespec="minutes"),
        fingerprint=cs.digest([cs.norm(body), sha]),
    )


def read_batch(c, l, b):
    return [
        dict(x)
        for x in c.execute(
            "select * from posts where channel=? and batch=? order by at",
            (l["channel"], cs.safe_id(b)),
        )
    ]


def ingest(c, l, b, file):
    b = cs.safe_id(b)
    cid = l["channel"]
    channel_agent.load(l)
    p = Path(file).resolve()
    need(
        p.is_file() and p.stat().st_size <= 1024 * 1024,
        "File không hợp lệ hoặc quá lớn",
    )
    lines = [x for x in p.read_text("utf-8-sig").splitlines() if x.strip()]
    need(1 <= len(lines) <= 20, "Mỗi lô cần 1 đến 20 dòng")
    need(not read_batch(c, l, b), "Mã lô đã dùng. Xem posts-status")
    errors = []
    good = []
    seen = {
        k: {
            x[0]
            for x in c.execute("select " + k + " from posts where channel=?", (cid,))
        }
        for k in ("id", "fingerprint", "at")
    }
    for i, s in enumerate(lines, 1):
        try:
            row = validate(json.loads(s), l, p.parent)
            for k, values in seen.items():
                need(row[k] not in values, "Trùng " + k + " trong lô hoặc lịch sử kênh")
            for k in seen:
                seen[k].add(row[k])
            good.append(row)
        except (ValueError, TypeError, KeyError, OSError) as e:
            errors.append(f"Dòng {i} · {e}")
            cs.log(c, cid, "post", f"{b}/{i}", "loi", e)
    need(not errors, "Chưa nhập lô. " + " | ".join(errors))
    with cs.transaction(c):
        for r in good:
            c.execute(
                """insert into posts(channel,batch,id,body,image,image_sha,at,fingerprint,state,updated) values(?,?,?,?,?,?,?,?,'cho_dang',?)""",
                (
                    cid,
                    b,
                    r["id"],
                    r["body"],
                    r["image"],
                    r["image_sha"],
                    r["at"],
                    r["fingerprint"],
                    stamp(),
                ),
            )
            cs.log(c, cid, "post", r["id"], "cho_dang", b)


def change(c, row, state, detail, remote=""):
    with cs.transaction(c):
        c.execute(
            "update posts set state=?,detail=?,updated=?,remote=? where channel=? and id=?",
            (state, str(detail)[:350], stamp(), remote, row["channel"], row["id"]),
        )
        cs.log(c, row["channel"], "post", row["id"], state, detail)


def preview(c, l, b):
    items = read_batch(c, l, b)
    need(items, "Lô không tồn tại")
    waiting = [x for x in items if x["state"] == "cho_dang"]
    return dict(
        batch=b,
        alias=l["alias"],
        items=items,
        pending=len(waiting),
        confirm=cs.digest([l, waiting])[:16],
    )


def run_batch(c, l, b, confirm, send):
    plan = preview(c, l, b)
    need(confirm == plan["confirm"], "Lô đã thay đổi. Xem lại kế hoạch")
    need(
        all(x["state"] not in ("dang_gui", "can_doi_chieu") for x in plan["items"]),
        "Phải đối chiếu kết quả chưa rõ trước khi tiếp tục",
    )
    items = [x for x in plan["items"] if x["state"] == "cho_dang"]
    if not items:
        return plan
    with worker.owner(l):
        for i, row in enumerate(items):
            if i:
                worker.rest(l, 60, 120)
            worker.check(l)
            submitted = False

            def before_submit():
                nonlocal submitted
                worker.check(l)
                need(not submitted, "Đã thực hiện bước gửi")
                check_ready(row)
                change(c, row, "dang_gui", "Đang xác nhận với YouTube")
                submitted = True

            try:
                check_ready(row)
                remote = send(l, row, before_submit)
                need(submitted and remote, "Chưa nhận xác nhận lịch")
                change(c, row, "da_hen_lich", "Đã xác nhận lịch trên giao diện", remote)
            except Exception as e:
                change(c, row, "can_doi_chieu" if submitted else "loi", e)
                raise RuntimeError(f"Dừng tại {row['id']} · {e}") from e
    return preview(c, l, b)


def check_ready(r):
    need(
        datetime.fromisoformat(r["at"]) > now() + timedelta(minutes=1),
        "Quá sát giờ đăng",
    )
    if r["image"]:
        need(image_hash(Path(r["image"])) == r["image_sha"], "File ảnh đã đổi")


def setup(sub):
    for key in ("posts-import", "posts-run", "posts-status", "posts-reconcile"):
        p = sub.add_parser(key)
        p.add_argument("--alias", required=True)
        p.add_argument("--batch", required=key != "posts-status")
        if key == "posts-import":
            p.add_argument("--file", required=True)
        elif key == "posts-run":
            p.add_argument("--execute", action="store_true")
            p.add_argument("--confirm")
        elif key == "posts-reconcile":
            p.add_argument("--id", required=True)
            p.add_argument(
                "--verified",
                choices=["da_dang", "da_hen_lich", "chua_gui"],
                required=True,
            )
            p.add_argument("--post-id", default="")


def dispatch(a):
    l = cs.linked(a.alias)
    with cs.db() as c:
        if a.cmd == "posts-import":
            ingest(c, l, a.batch, a.file)
        if a.cmd == "posts-run" and a.execute:
            from community_posts import schedule

            return run_batch(c, l, a.batch, a.confirm, schedule)
        if a.cmd == "posts-reconcile":
            rows = [x for x in read_batch(c, l, a.batch) if x["id"] == a.id]
            need(
                len(rows) == 1
                and rows[0]["state"]
                in ("dang_gui", "can_doi_chieu", "da_hen_lich", "loi"),
                "Không có bài phù hợp",
            )
            r = rows[0]
            if a.verified == "chua_gui":
                need(
                    r["state"] == "loi" and not r["remote"],
                    "Không tự gửi lại bài chưa rõ kết quả",
                )
                change(c, r, "cho_dang", "Đã kiểm tra lỗi trước khi gửi")
            else:
                need(
                    re.fullmatch(r"[\w-]{8,100}", a.post_id, re.ASCII)
                    and (not r["remote"].startswith("Ug") or r["remote"] == a.post_id),
                    "Cần ID bài đã xác minh",
                )
                change(c, r, a.verified, "Đã đối chiếu thủ công", a.post_id)
        if a.batch:
            return preview(c, l, a.batch)
        return [
            dict(r)
            for r in c.execute(
                "select batch,id,at,state,detail,remote from posts where channel=? order by at desc limit 100",
                (l["channel"],),
            )
        ]
