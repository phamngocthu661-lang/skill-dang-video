"""YouTube channel Posts composer, local time UTC+7. No direct publish fallback."""

from datetime import datetime
from pathlib import Path
import json, re
import studio
from human_actions import native_file, check, until
from community_controls import (
    opened,
    press,
    labels,
    node,
    value,
    type_value,
    confirm_click,
    health,
)
from post_queue import check_ready

BOX = ":is(ytd-backstage-post-creation-box-renderer,ytd-backstage-post-creation-box,yt-backstage-post-creation-box-renderer)"
DIALOG = ":is(ytd-schedule-post-dialog-renderer,ytd-backstage-post-schedule-dialog-renderer,yt-confirm-dialog-renderer,tp-yt-paper-dialog,[role=dialog])"
BUTTON = ":is(button,[role=button],tp-yt-paper-button)"


def date_labels(t):
    return [
        t.strftime("%Y-%m-%d"),
        t.strftime("%d/%m/%Y"),
        f"{t.day} thg {t.month}, {t.year}",
        f"{t.day} tháng {t.month}, {t.year}",
        f"{t.day} tháng {t.month} năm {t.year}",
        t.strftime("%b ") + str(t.day) + t.strftime(", %Y"),
    ]


def set_date(u, t):
    btn = studio.select(
        u,
        DIALOG
        + ' :is(#datepicker-trigger,#date-picker-trigger,#date-input input,input[aria-label="Ngày"],input[aria-label="Date"],[aria-haspopup=dialog][id*=date])',
    )
    dates = date_labels(t)
    if value(u, btn) not in dates:
        if node(u, btn, "e.tagName==='INPUT' && e.type==='text' && !e.readOnly"):
            fmt = 0 if re.fullmatch(r"\d{4}-\d\d-\d\d", value(u, btn)) else 1
            type_value(u, btn, dates[fmt])
        else:
            press(u, btn)
            selector = studio.select(
                u,
                ":is(.calendar-day,button,[role=gridcell],[data-date])",
                "[e.getAttribute('aria-label'),e.getAttribute('data-date'),e.title].some(v=>"
                + json.dumps(dates)
                + ".includes(v))",
            )
            press(u, selector)
    return btn


def compose(u, r, start):
    t = datetime.fromisoformat(r["at"])
    clock = t.strftime("%H:%M")
    health(u)
    check(
        u.verified and u.js("new Date().getTimezoneOffset()===-420"),
        "Sai múi giờ hoặc kênh",
    )
    existing = u.js(
        """[...document.querySelectorAll('ytd-backstage-post-renderer #content-text,ytd-post-renderer #content-text')].map(n=>n.innerText)"""
    )
    from community_store import norm

    check(
        not any(norm(v) == norm(r["body"]) for v in existing),
        "Bài đã xuất hiện trên kênh",
    )
    s = studio.select(u, BOX + " :is([contenteditable=true],textarea)")
    if r["image"]:
        check(not attached(u), "Đã có ảnh trong khung soạn")
    if not r["image"]:
        check(
            not u.js(
                "!!document.querySelector("
                + json.dumps(
                    BOX
                    + " :is(#poll-container:not([hidden]) input,#image-preview img, #attachments img)"
                )
                + ")"
            ),
            "Đã có tệp kèm trong ô soạn",
        )
    type_value(u, s, r["body"], True)
    if r["image"]:
        press(
            u,
            labels(
                u,
                BOX + " " + BUTTON,
                ["Hình ảnh", "Ảnh", "Image", "Thêm hình ảnh", "Add image"],
            ),
        )
        picker = DIALOG + " :is(#select-files-button,#select-files,button)"
        if u.js("document.hasFocus()"):
            press(
                u,
                labels(
                    u,
                    picker,
                    [
                        "Chọn tệp từ máy tính",
                        "Chọn tệp",
                        "Select files",
                        "Select from computer",
                        "Select from your computer",
                    ],
                ),
            )
        native_file(u.w, Path(r["image"]), lambda: check_ready(r))
        until(lambda: u.js("document.hasFocus()"), "Mất tiêu điểm sau khi chọn ảnh")
        if u.js(
            '!!document.querySelector("ytd-backstage-image-upload-dialog-renderer")'
        ):
            press(u, labels(u, DIALOG + " " + BUTTON, ["Xong", "Done"]))
        until(lambda: attached(u), "Chưa xác nhận được ảnh", 40)
    arrow = studio.select(
        u,
        BOX
        + ' :is(#dropdown-button,#schedule-button,#expand-button,#dropdown-trigger,button[aria-haspopup=menu],button[aria-label*="chedule"],button[aria-label*="lịch"])',
    )
    press(u, arrow)
    if not u.js("!!document.querySelector(" + json.dumps(DIALOG + " input") + ")"):
        press(
            u,
            labels(
                u,
                ":is(ytd-menu-service-item-renderer,tp-yt-paper-item,[role=menuitem],yt-list-item-view-model)",
                ["Lên lịch", "Schedule", "Lên lịch đăng bài", "Schedule post"],
            ),
        )
    date = set_date(u, t)
    tm = studio.select(
        u,
        DIALOG
        + ' :is(#time-of-day-container input,#time-input input,input[aria-label="Time"],input[aria-label="Giờ"],input[aria-label="Thời gian"])',
    )
    if value(u, tm) != clock:
        type_value(u, tm, clock)
    btn = labels(
        u,
        DIALOG + " " + BUTTON,
        ["Lên lịch", "Schedule", "Lên lịch đăng bài", "Schedule post"],
    )

    def verify():
        check(
            value(u, s) == r["body"]
            and value(u, date) in date_labels(t)
            and value(u, tm) == clock,
            "Nội dung hoặc giờ hẹn không khớp",
        )
        check(
            node(
                u,
                btn,
                r"""(()=>{let d=e.closest('[role=dialog],tp-yt-paper-dialog,ytd-schedule-post-dialog-renderer,ytd-backstage-post-schedule-dialog-renderer');if(!d||d.querySelector('[aria-invalid=true]')||new Date().getTimezoneOffset()!==-420)return false;let zones=d.innerText.match(/(?:GMT|UTC)\s*[+\-−]\d{1,2}(?::\d\d)?/gi)||[];return zones.every(z=>/^\w{3}\s*\+0?7(:00)?$/i.test(z))&&/^(Lên lịch|Lên lịch đăng bài|Schedule|Schedule post)$/i.test(e.innerText.trim())})()""",
            ),
            "Múi giờ hoặc nút hẹn không hợp lệ",
        )
        check(not r["image"] or attached(u), "Ảnh đã thay đổi")
        check_ready(r)

    def receipt():
        health(u)
        return u.js(
            r"""(()=>{let nodes=[...document.querySelectorAll('ytd-backstage-post-renderer, ytd-post-renderer')].filter(e=>e.getClientRects().length&&e.querySelector('#content-text')?.innerText.trim().normalize('NFC')===BODY&&/scheduled|đã lên lịch|đã hẹn lịch/i.test(e.innerText));if(nodes.length===1)return nodes[0].querySelector('a[href*="/post/"]')?.href.match(/\/post\/([\w-]+)/)?.[1]||'verified-list';let toasts=[...document.querySelectorAll('tp-yt-paper-toast,yt-notification-action-renderer,[role=status]')].filter(e=>e.getClientRects().length&&/^(?:post scheduled|your post has been scheduled|đã lên lịch (?:cho )?bài đăng|bài đăng đã được lên lịch)(?:[.! ]|$)/i.test(e.innerText.trim()));return toasts.length===1?'verified-toast':null})()""".replace(
                "BODY", json.dumps(r["body"])
            )
        )

    def ready():
        verify()
        check(not receipt(), "Đang hiển thị xác nhận cũ, cần đối chiếu")

    confirm_click(u, btn, ready, start)
    result = until(
        receipt, "Chưa rõ YouTube lưu lịch chưa. Đối chiếu trước khi tiếp tục", 20
    )
    return (
        result
        if not result.startswith("verified-")
        else result + "-" + r["fingerprint"]
    )


def attached(u):
    return u.js(
        "Array.from(document.querySelectorAll("
        + json.dumps(
            BOX
            + " :is(#image-preview img,#attachments img,ytd-backstage-image-renderer img,#image-container img)"
        )
        + ")).filter(n=>n.getClientRects().length&&n.complete&&n.naturalWidth>0).length===1"
    )


def schedule(l, row, before_submit):
    with opened(l, "posts") as u:
        return compose(u, row, before_submit)
