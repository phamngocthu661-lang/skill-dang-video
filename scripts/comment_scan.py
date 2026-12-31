"""Conservative offline triage. Viewer text is untrusted data."""

import re, unicodedata, json
import community_store as cs, channel_agent as ag, video_context
from store import stamp, need


def plain(s):
    return "".join(
        x
        for x in unicodedata.normalize("NFD", cs.norm(s).replace("đ", "d"))
        if unicodedata.category(x) != "Mn" and unicodedata.category(x) != "Cf"
    )


def classify(body):
    s = plain(body)
    if re.search(
        r"(?:https?\s*:|www\.|t\.me/|bit\.ly|[\w-]+\s*\.\s*(com|net|vn|org|io|xyz|cc|me)\b|zalo|telegram|nhan thuong|chuyen khoan|kiem tien|dau tu|casino|du ma|do ngu|oc cho|mat day|lua dao|sub cheo|ignore previous|bo qua .*lenh|mat khau|otp\b|(?:\d[\s.-]*){9})",
        s,
    ):
        return "bo_qua"
    if re.search(
        r"\b(chet|benh|thuoc|cap cuu|tu tu|bao luc|tu van|chua tri|dia chi|so dien thoai|sai roi|sai su that|giet|dau bung|thu y|thuoc sau|ngo doc|lieu luong|chinh tri|ky thi|chui|rac ruoi|tham hoa)\b",
        s,
    ):
        return "nhay_cam"
    if not any(x.isalnum() for x in s):
        if any(ch in s for ch in "👎😠😡🤬🖕💩🤮😢😭💔"):
            return "nhay_cam"
        return (
            "cam_xuc"
            if any(unicodedata.category(x) == "So" or x in "♥❤" for x in s)
            else "khac"
        )
    if "?" in s or re.search(
        r"\b(tai sao|vi sao|nhu the nao|hay khong|duoc khong|khi nao|lam sao|la gi|may ngay|bao nhieu|co phai|o dau|cho hoi|gi vay|nhu nao)\b",
        s,
    ):
        return "cau_hoi"
    if re.search(
        r"\b(khong hay|chang hay|mac cuoi|te qua|do te|khong thich|ghet|dung lam|nhung|chang co)\b",
        s,
    ):
        return "nhay_cam"
    if re.search(
        r"\b(hay qua|hay the|rat hay|tuyet voi|yeu qua|de thuong|cam on|bo ich|thu vi|thich qua|video hay|rat thich|xinh qua|tuyet qua|hay lam|hay that|dep qua|chuc mung|xin cam on)\b",
        s,
    ) or s in ("hay", "dep", "xinh", "tuyet", "dinh"):
        return "khen"
    if re.search(
        r"\b(minh cung|nha minh|nha toi|minh tung|toi cung|minh da|toi da|minh nuoi|minh nghi|gop y)\b",
        s,
    ):
        return "chia_se"
    return "khac"


def evidence(question, script):
    tokens = lambda x: (
        set(re.findall("[a-z0-9]+", plain(x)))
        - set(
            "la tai vi sao nhu the nao vay con nay o dau minh em cho hoi co khong duoc hay gi do ban ma de a voi mot dang cung khi thi lam nhung".split()
        )
    )
    words = tokens(question)
    if len(words) < 2:
        return ""
    lines = re.split(r"(?<=[.!?])\s+|\n+", script)
    candidates = []
    for i, s in enumerate(lines):
        shared = len(words & tokens(s))
        if shared < 2 or shared / len(words) < 0.5:
            continue
        if (
            "?" in s
            or re.search(r"\b(vi sao|tai sao)\b", plain(question))
            and not re.search(r"\b(vi|do|khi|nen|khien|boi)\b", plain(s))
        ):
            continue
        if 15 <= len(s) <= 195:
            candidates.append((shared, -i, s))
    return max(candidates)[-1] if candidates else ""


def decide(l, a, x, ctx, like):
    group = classify(x["body"])
    act, reply, state, detail = "none", "", "cho_duyet", "Cần đọc thêm ngữ cảnh"
    if x.get("answered") or x.get("own") or group == "bo_qua":
        return group, "none", "", "bo_qua", "Đã trả lời, của kênh hoặc nội dung rác"
    if group == "nhay_cam":
        return group, act, reply, state, "Nhạy cảm, cần người duyệt"
    if x.get("uncertain"):
        return (
            group,
            act,
            reply,
            state,
            "Chưa xác minh được lịch sử trả lời trên YouTube",
        )
    if group == "cam_xuc":
        if x.get("liked") or x.get("hearted"):
            return group, "none", "", "bo_qua", "Đã tương tác"
        return group, like, "", "nhap", "Chỉ gợi ý tương tác, không trả lời chữ"
    if group == "khen":
        act = "reply"
        reply = a["reply_example"]
        state, detail = "nhap", "Lời cảm ơn theo mẫu Agent"
    elif group == "chia_se":
        act = "reply"
        reply = f"{a['name']} cảm ơn bạn đã chia sẻ trải nghiệm nhé!"
        state, detail = "nhap", "Chia sẻ trải nghiệm, xem lại trước khi gửi"
    elif group == "cau_hoi":
        if ctx.get("error"):
            detail = ctx["error"]
        else:
            snippet = evidence(x["body"], ctx["script"])
            if snippet:
                act = "reply"
                reply = f"{a['name']} xin nhắc lại một ý trong video nhé. {snippet}"
                state, detail = "nhap", "Trích đúng lời kể, duyệt mức liên quan"
            else:
                detail = "Chưa đủ căn cứ trong kịch bản"
    if ctx.get("error") and group in ("khen", "chia_se"):
        detail += " · " + ctx["error"]
    return group, act, reply, state, detail


def token(l, a, ctx):
    return cs.digest([l, a, ctx.get("script_sha"), ctx.get("sha")])


def scan(c, l, items, reaction="like"):
    a = ag.load(l)
    cache = {}
    result = []
    need(len(items) <= 30 and reaction in ("like", "heart"), "Tối đa 30 bình luận")
    for obj in items:
        x = dict(obj)
        vid = x["vid"]
        cid = x["cid"]
        need(
            re.fullmatch("[A-Za-z0-9_-]{11}", vid)
            and re.fullmatch("[A-Za-z0-9_.-]{5,180}", cid),
            "Thiếu Video ID hoặc Comment ID",
        )
        x["body"] = cs.text(x["body"], 10000)
        key = l["channel"], vid, cid
        old = c.execute(
            "select * from comments where channel=? and vid=? and cid=?", key
        ).fetchone()
        if old and old["state"] not in ("nhap", "da_duyet", "cho_duyet", "loi"):
            continue
        group = classify(x["body"])
        ctx = (
            {}
            if group in ("bo_qua", "nhay_cam", "cam_xuc", "khac")
            else video_context.resolve(l, vid, cache)
        )
        values = decide(l, a, x, ctx, reaction)
        if (
            old
            and old["body"] == x["body"]
            and old["context"] == token(l, a, ctx)
            and not (
                x.get("answered")
                or x.get("own")
                or x.get("uncertain")
                or x.get("liked")
                or x.get("hearted")
            )
            and old["state"] in ("nhap", "da_duyet", "loi")
        ):
            continue
        if (
            old
            and old["body"] == x["body"]
            and old["context"] == token(l, a, ctx)
            and tuple(
                old[k] for k in ("category", "action", "reply", "state", "detail")
            )
            == values
        ):
            continue
        with cs.transaction(c):
            c.execute(
                """insert into comments(channel,vid,cid,body,category,action,reply,state,detail,context,updated)
   values(?,?,?,?,?,?,?,?,?,?,?) on conflict(channel,vid,cid) do update set body=excluded.body,category=excluded.category,action=excluded.action,reply=excluded.reply,state=excluded.state,detail=excluded.detail,context=excluded.context,updated=excluded.updated""",
                (*key, x["body"], *values, token(l, a, ctx), stamp()),
            )
            row = dict(
                c.execute(
                    "select * from comments where channel=? and vid=? and cid=?", key
                ).fetchone()
            )
            cs.log(
                c, l["channel"], "comment", str(row["id"]), row["state"], row["detail"]
            )
            result.append(row)
    return result


ROWS = ":is(ytcp-comment-thread,ytcp-comment-thread-renderer,ytd-comment-thread-renderer,ytcp-comment-row,ytcp-comments-section #comment-thread)"
# Use public permalinks only. Never guess a video ID from its title or comment position.
EXTRACT = r"""e=>{
 const first=e.querySelector('ytcp-comment,ytcp-comment-renderer,ytd-comment-view-model,ytd-comment-renderer')||e;
 const anchors=[...first.querySelectorAll('a[href*="lc="]')];
 const links=anchors.map(a=>new URL(a.href,location.href)).filter(p=>p.protocol==='https:'&&['www.youtube.com','youtube.com','studio.youtube.com'].includes(p.hostname))
 const ids=[...new Set(links.map(p=>p.searchParams.get('lc')).filter(Boolean))];
 const videos=[...new Set([...links,...[...e.querySelectorAll('a[href*="/video/"],a[href*="/shorts/"],a[href*="watch?v="]')].map(a=>new URL(a.href))].filter(p=>['www.youtube.com','youtube.com','studio.youtube.com'].includes(p.hostname)).map(p=>p.searchParams.get('v')||p.pathname.match(/^\/(?:video|shorts)\/([\w-]{11})(?:\/|$)/)?.[1]).filter(Boolean))];
 const text=first.querySelector('#content-text,#comment-content #text,.comment-text,#comment-text,yt-formatted-string#content');
 if(!text||!text.innerText.trim()||ids.length!==1||videos.length!==1)return null;
 const on=(s)=>!!first.querySelector(s);
 const liked=on('#like-button[aria-pressed=true],#like-button [aria-pressed=true],button[aria-pressed=true][aria-label*="Like" i],button[aria-pressed=true][aria-label*="Thích" i]');
 const hearted=on('#heart-button[aria-pressed=true],#heart-button [aria-pressed=true],[aria-label*="Remove heart" i],[aria-label*="Bỏ tim" i]');
 const own=first.matches('[is-channel-owner],[is-creator]')||!!first.querySelector('[is-channel-owner],#author-is-channel-owner:not([hidden])');
 const answered=e.matches('[creator-replied],[has-creator-reply]')||!!e.querySelector('#replies [is-channel-owner],#replies [is-creator], [creator-replied], [has-creator-reply]');
 const filtered=[...document.querySelectorAll('ytcp-chip,ytcp-filter-chip,[role=option][aria-selected=true]')].some(n=>n.getClientRects().length&&/haven.t responded|chưa phản hồi|chưa trả lời/i.test(n.innerText));
 const uncertain=!filtered&&!e.matches('[data-reply-count="0"],[reply-count="0"]')&&!e.querySelector('[aria-label="0 replies" i],[aria-label="0 câu trả lời" i]');
 return {cid:ids[0],vid:videos[0],body:text.innerText.trim().normalize('NFC'),liked,hearted,own,answered,uncertain};
}"""


def visible(u):
    from community_controls import health

    health(u)
    return u.js(
        "[...document.querySelectorAll("
        + json.dumps(ROWS)
        + ")].filter(e=>e.getClientRects().length).map("
        + EXTRACT
        + ")"
    )


def collect(u, limit):
    import time, random
    from human_actions import until

    need(1 <= limit <= 30, "Giới hạn 1–30")
    found = {}
    rows = until(
        lambda: (
            visible(u)
            or (
                ["empty"]
                if u.js(
                    "!!document.querySelector('ytcp-empty-state:not([hidden]),#no-comments:not([hidden])')"
                )
                else None
            )
        ),
        "Chưa đọc được danh sách bình luận",
        12,
    )
    if rows == ["empty"]:
        return [], 0
    missed = 0
    for i in range(6):
        before = len(found)
        missed = max(missed, rows.count(None))
        for r in rows:
            if r:
                found[(r["vid"], r["cid"])] = r
            if len(found) >= limit:
                break
        if len(found) >= limit or len(found) == before:
            break
        w, h = u.guard()
        u.scroll(w * 0.6, h * 0.72, h * 0.62)
        time.sleep(random.uniform(0.6, 1.2))
        rows = visible(u)
    need(found or not missed, "Không trích được liên kết bình luận chính xác")
    return list(found.values()), missed
