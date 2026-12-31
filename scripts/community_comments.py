"""Preview by default, explicit per-run approval. Revalidate the permalink before any action."""

import json
import community_store as cs, community_worker as worker
import channel_agent as ag, comment_scan as scan, video_context
from store import need, stamp
from community_controls import (
    opened,
    labels,
    type_value,
    value,
    press,
    confirm_click,
    health,
    node,
)
from human_actions import check, until
import studio


def target(u, r):
    expr = "(" + scan.EXTRACT + ")(e)"
    key = json.dumps(cs.encode([r["vid"], r["cid"]]))
    return studio.select(
        u,
        scan.ROWS,
        "(()=>{let v="
        + expr
        + ";return v && JSON.stringify([v.vid,v.cid])==="
        + key
        + "})()",
    )


def act(u, r, start):
    check(u.verified, "Chưa xác minh kênh")
    s = target(u, r)
    mode = r["action"]

    def verify():
        x = node(u, s, "(" + scan.EXTRACT + ")(e)")
        check(
            x and all(x[k] == r[k] for k in ("cid", "vid", "body")),
            "Bình luận đã đổi hoặc bị di chuyển",
        )
        check(
            not (x["own"] or x["answered"] or x["uncertain"]),
            "Chưa xác minh tình trạng trả lời",
        )
        if mode != "reply":
            check(not (x["liked"] or x["hearted"]), "Đã có cảm xúc")
        return x

    verify()

    def check_button(button, names):
        check(
            node(
                u,
                button,
                "[e.innerText,e.getAttribute('aria-label'),e.title].some(t=>t&&"
                + json.dumps(names)
                + ".includes(t.trim().normalize('NFC')))",
            ),
            "Nút phản hồi đã thay đổi",
        )

    if mode in ("like", "heart"):
        btn = studio.select(
            u,
            s
            + " :is(#"
            + mode
            + "-button, #"
            + mode
            + "-button button, button[aria-pressed])",
            """e.getAttribute('aria-pressed')==='false' && (e.closest('#"""
            + mode
            + """-button')||"""
            + (
                "/^(Thích|Like)( |$)/i"
                if mode == "like"
                else "/^(Thả tim|Heart|Love)( |$)/i"
            )
            + """.test(e.getAttribute('aria-label')||''))""",
        )

        def verify_reaction():
            verify()
            pattern = (
                "/^(Thích|Like)( |$)/i"
                if mode == "like"
                else "/^(Thả tim|Heart|Love)( |$)/i"
            )
            check(
                node(
                    u,
                    btn,
                    "e.getAttribute('aria-pressed')==='false' && (e.closest('#"
                    + mode
                    + "-button')||"
                    + pattern
                    + ".test(e.getAttribute('aria-label')||'')) && !e.closest('#replies')",
                ),
                "Nút tương tác đã thay đổi",
            )

        confirm_click(u, btn, verify_reaction, start)

        def seen():
            x = node(u, s, "(" + scan.EXTRACT + ")(e)")
            return (
                x
                and x["cid"] == r["cid"]
                and x["vid"] == r["vid"]
                and x["liked" if mode == "like" else "hearted"]
            )

        until(seen, "Chưa xác nhận được cảm xúc", 10)
        return
    check(mode == "reply" and r["reply"], "Thiếu nội dung")
    press(
        u,
        labels(
            u,
            s + " :is(button,[role=button],ytcp-button)",
            ["Reply", "Trả lời", "Phản hồi"],
        ),
    )
    editor = studio.select(u, s + " :is([contenteditable=true],textarea)")
    verify()
    type_value(u, editor, r["reply"], True)
    send = labels(
        u,
        s
        + " :is(ytcp-comment-reply-dialog,ytcp-commentbox,ytcp-comment-box,ytd-commentbox,#reply-dialog,#replybox,#reply-box,#reply-form) :is(button,[role=button],ytcp-button)",
        ["Reply", "Trả lời", "Phản hồi"],
    )

    def ready():
        verify()
        check_button(send, ["Reply", "Trả lời", "Phản hồi"])
        check(value(u, editor) == r["reply"], "Bản trả lời đã thay đổi")

    confirm_click(u, send, ready, start)

    def receipt():
        health(u)
        return node(
            u,
            s,
            "(()=>{let x=("
            + scan.EXTRACT
            + ")(e);return x&&x.vid==="
            + json.dumps(r["vid"])
            + "&&x.cid==="
            + json.dumps(r["cid"])
            + "&&[...e.querySelectorAll('#replies #content-text, #replies #comment-text, #replies .comment-text')].some(n=>n.innerText.trim().normalize('NFC')==="
            + json.dumps(r["reply"])
            + " && (x.answered||n.closest('[is-channel-owner],[is-creator]')))})()",
        )

    until(receipt, "Đối chiếu phản hồi trên YouTube, không tự gửi lại", 12)


def browser_send(l, r, start):
    with opened(l, "comments") as u:
        items, _ = scan.collect(u, 30)
        need(
            any(x["cid"] == r["cid"] and x["vid"] == r["vid"] for x in items),
            "Không tìm thấy bình luận trong danh sách hiện tại",
        )
        act(u, r, start)


def get(c, l, i):
    row = c.execute(
        "select * from comments where id=? and channel=?", (i, l["channel"])
    ).fetchone()
    need(row, "Không có bình luận này trên kênh")
    return dict(row)


def state(c, r, status, detail):
    with cs.transaction(c):
        c.execute(
            "update comments set state=?,detail=?,updated=? where id=? and channel=?",
            (status, detail[:300], stamp(), r["id"], r["channel"]),
        )
        cs.log(c, r["channel"], "comment", str(r["id"]), status, detail)


def check_context(l, r, a, cache):
    group = r["category"]
    need(
        group not in ("nhay_cam", "bo_qua", "khac"),
        "Bình luận chỉ chuyển duyệt, không tự xử lý",
    )
    ctx = (
        video_context.resolve(l, r["vid"], cache)
        if group in ("khen", "chia_se", "cau_hoi")
        else {}
    )
    need(
        scan.token(l, a, ctx) == r["context"],
        "Agent, liên kết hoặc lời kể đã đổi, cần tạo lại nháp",
    )
    if group == "cau_hoi":
        need(
            ctx.get("script") and r["action"] == "reply",
            "Không có kịch bản đã đối chiếu",
        )
    if r["action"] == "reply":
        cs.text(r["reply"], 1200)
    else:
        need(
            r["action"] in ("like", "heart")
            and group in ("khen", "chia_se", "cam_xuc"),
            "Hành động không được phép",
        )


def plan(c, l, ids, auto=False):
    need(1 <= len(ids) <= 5 and len(ids) == len(set(ids)), "Chọn 1–5 mã khác nhau")
    rows = [get(c, l, i) for i in ids]
    a = ag.load(l)
    cache = {}
    for r in rows:
        need(
            r["state"] == ("nhap" if auto else "da_duyet"),
            "Chưa duyệt hoặc đã tương tác",
        )
        if auto:
            need(
                r["category"] in ("khen", "cam_xuc")
                and r["action"] in ("reply", "like", "heart"),
                "Tự động chỉ dành cho lời khen và cảm xúc",
            )
        check_context(l, r, a, cache)
    return dict(items=rows, automatic=auto, confirm=cs.digest([l, a, rows, auto])[:16])


def send(c, l, ids, auto, confirm, driver):
    batch = plan(c, l, ids, auto)
    need(batch["confirm"] == confirm, "Cần xem lại nội dung và xác nhận đúng lô")
    result = []
    with worker.owner(l):
        for i, r in enumerate(batch["items"]):
            if i:
                worker.rest(l, 45, 90)
            started = False

            def start():
                nonlocal started
                worker.check(l)
                need(not started and get(c, l, r["id"]) == r, "Nháp đã thay đổi")
                check_context(l, r, ag.load(l), {})
                state(c, r, "dang_gui", "Đã đến bước tương tác")
                started = True

            try:
                if auto and r["action"] == "reply":
                    need(
                        not c.execute(
                            "select 1 from comments where channel=? and reply=? and state in ('da_gui','can_doi_chieu','dang_gui')",
                            (l["channel"], r["reply"]),
                        ).fetchone(),
                        "Không lặp lại cùng một câu tự động",
                    )
                driver(l, r, start)
                need(started, "Không có xác nhận gửi")
                state(c, r, "da_gui", "Đã xác nhận trên giao diện")
                result.append(get(c, l, r["id"]))
            except Exception as e:
                state(c, r, "can_doi_chieu" if started else "loi", str(e))
                raise
    return result


def review(c, l, i, action=None, reply=None):
    r = get(c, l, i)
    need(
        r["state"] in ("nhap", "cho_duyet", "da_duyet", "loi"),
        "Không duyệt lại mục đã xử lý hoặc chưa rõ kết quả",
    )
    if action == "skip":
        state(c, r, "bo_qua", "Bỏ qua theo yêu cầu")
        return get(c, l, i)
    need(
        not r["detail"].startswith("Chưa xác minh được lịch sử"),
        "Đối chiếu trực tiếp trên Studio",
    )
    r["action"] = action or r["action"]
    r["reply"] = (
        cs.text(reply if reply is not None else r["reply"], 1200)
        if r["action"] == "reply"
        else ""
    )
    check_context(l, r, ag.load(l), {})
    with cs.transaction(c):
        c.execute(
            "update comments set reply=?,action=?,state='da_duyet',updated=? where id=?",
            (r["reply"], r["action"], stamp(), i),
        )
        cs.log(c, r["channel"], "comment", str(i), "da_duyet", r["action"])
    return get(c, l, i)


def setup(sub):
    for k in (
        "comments-scan",
        "comments-log",
        "comments-review",
        "comments-send",
        "comments-context",
        "comments-reconcile",
    ):
        p = sub.add_parser(k)
        p.add_argument("--alias", required=True)
        if k == "comments-scan":
            p.add_argument("--limit", type=int, default=15, choices=range(1, 31))
            p.add_argument("--reaction", choices=["like", "heart"], default="like")
        elif k == "comments-review":
            p.add_argument("--id", required=True, type=int)
            p.add_argument("--action", choices=["like", "heart", "reply", "skip"])
            p.add_argument("--reply")
        elif k == "comments-send":
            p.add_argument("--ids", type=int, nargs="+", required=True)
            p.add_argument("--auto", action="store_true")
            p.add_argument("--execute", action="store_true")
            p.add_argument("--confirm")
        elif k == "comments-context":
            p.add_argument("--video", required=True)
        elif k == "comments-reconcile":
            p.add_argument("--id", required=True, type=int)
            p.add_argument("--verified", required=True, choices=["da_gui", "bo_qua"])


def dispatch(a):
    l = cs.linked(a.alias)
    with cs.db() as c:
        if a.cmd == "comments-log":
            return dict(
                items=[
                    dict(x)
                    for x in c.execute(
                        "select * from comments where channel=? order by updated desc,id desc limit 100",
                        (l["channel"],),
                    )
                ],
                events=[
                    dict(x)
                    for x in c.execute(
                        "select * from log where channel=? and kind='comment' order by id desc limit 100",
                        (l["channel"],),
                    )
                ],
            )
        if a.cmd == "comments-context":
            return video_context.context(l, a.video)
        if a.cmd == "comments-review":
            return review(c, l, a.id, a.action, a.reply)
        if a.cmd == "comments-reconcile":
            r = get(c, l, a.id)
            need(
                r["state"] in ("dang_gui", "can_doi_chieu"),
                "Chỉ dùng cho kết quả chưa rõ",
            )
            state(c, r, a.verified, "Đã kiểm tra thủ công")
            return get(c, l, a.id)
        if a.cmd == "comments-send":
            if not a.execute:
                return plan(c, l, a.ids, a.auto)
            return send(c, l, a.ids, a.auto, a.confirm, browser_send)
        ag.load(l)
        with worker.owner(l), opened(l, "comments") as u:
            rows, missed = scan.collect(u, a.limit)
        drafts = scan.scan(c, l, rows, a.reaction)
        return dict(read=len(rows), unidentified=missed, drafts=drafts, mode="draft")
