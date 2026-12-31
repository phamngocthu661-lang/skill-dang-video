"""Read the visible UI. All clicks, scrolling, file entry and typing use HumanActions."""

import json, re, subprocess, psutil
from urllib.parse import urlsplit, unquote
from contextlib import contextmanager
from studio_controls import DraftUI
import studio
from human_actions import check, until, canonical, Editor
from store import need
import community_worker as worker


def labels(u, css, names):
    return studio.select(
        u,
        css,
        "[e.innerText,e.getAttribute('aria-label'),e.getAttribute('title')].some(v=>v&&"
        + json.dumps(names)
        + ".includes(v.trim().normalize('NFC')))",
    )


def node(u, selector, expr):
    return u.js(
        "(e=>e?("
        + expr
        + "):null)(document.querySelector("
        + json.dumps(selector)
        + "))"
    )


def value(u, s):
    return canonical(node(u, s, "e.value??e.innerText")).strip()


def reveal(u, s):
    for _ in range(12):
        u.guard()
        if u.locate(s):
            return
        info = node(
            u,
            s,
            "(()=>{let r=e.getBoundingClientRect();return [Math.max(5,Math.min(innerWidth-5,r.x+r.width/2)),innerHeight*.52,r.y+r.height/2-innerHeight*.5]})()",
        )
        check(info and abs(info[2]) > 10, "CONTROL_HIDDEN")
        u.scroll(info[0], info[1], min(540, max(-540, info[2])))
    check(u.locate(s), "Không thấy nút an toàn")


def press(u, s):
    reveal(u, s)
    u.click(s)


def type_value(u, s, body, empty=False):
    if empty:
        check(not value(u, s), "Đã có bản nháp trong trình soạn thảo")
    press(u, s)
    if empty:
        check(not value(u, s), "Nội dung trong ô đã đổi")
    with Editor(u, s) as editor:
        editor.type_text(body, clear_existing=not empty)
    check(value(u, s) == canonical(body), "Nội dung đọc lại không khớp")


def health(u):
    u.guard()
    check(
        not u.js(
            r"""[...document.querySelectorAll('[role=alert],yt-notification-action-renderer,ytcp-toast,yt-alert-renderer,ytcp-error-message')].some(e=>e.getClientRects().length&&/limit|too many|giới hạn|thử lại|try again|bị chặn|blocked|đã xảy ra lỗi|something went wrong/i.test(e.innerText))"""
        ),
        "Gặp giới hạn hoặc lỗi. Dừng kiểm tra",
    )


def confirm_click(u, s, verify, start):
    health(u)
    reveal(u, s)
    verify()
    x, y = u.hover(s)
    verify()
    health(u)
    check(
        node(u, s, '!e.disabled && !e.closest("[disabled],[aria-disabled=true]")')
        and u.js(
            "document.querySelector("
            + json.dumps(s)
            + ").contains(document.elementFromPoint("
            + str(x)
            + ","
            + str(y)
            + "))"
        ),
        "Nút gửi đã đổi",
    )
    start()
    u._final_check = (s, verify)
    try:
        u.click(s)
    finally:
        u._final_check = None


class CommunityUI(DraftUI):
    def hover(self, selector):
        x, y = super().hover(selector)
        pending = getattr(self, "_final_check", None)
        if pending:
            check(pending[0] == selector, "Mục tiêu đã đổi")
            pending[1]()
            health(self)
            check(not worker.stop_file().exists(), "Đã tạm dừng")
            check(
                self.js(
                    "(()=>{let e=document.querySelector("
                    + json.dumps(selector)
                    + ");return !!e&&!e.disabled&&!e.closest('[disabled],[aria-disabled=true]')&&e.contains(document.elementFromPoint("
                    + str(x)
                    + ","
                    + str(y)
                    + "))})()"
                ),
                "Nút đã đổi trước khi nhấn",
            )
        return x, y

    def guard(self):
        size = super().guard()
        if self.js(
            '!!document.querySelector(\'iframe[src*="recaptcha" i]:not([hidden]),form[action*="challenge/"]\')'
        ):
            raise ValueError("Cần xác minh tài khoản")
        return size

    def identify(self, kind):
        if kind == "comments":
            self.verify_identity()
            return
        self.guard()
        press(
            self,
            studio.select(
                self, "ytd-masthead #avatar-btn, ytd-masthead button#avatar-btn"
            ),
        )
        lines = until(
            lambda: self.js(
                """(()=>{let a=[...document.querySelectorAll('ytd-active-account-header-renderer,yt-multi-page-menu-section-renderer #account-header')].filter(e=>e.getClientRects().length&&e.innerText.includes('@'));return a.length===1?a[0].innerText.normalize('NFC').split('\\n').map(v=>v.trim()):null})()"""
            ),
            "Chưa xác minh được tài khoản",
        )
        check(
            canonical(self.row["channel_handle"]) in lines
            and canonical(self.row["youtube_channel_name"]) in lines,
            "Sai kênh đang hoạt động",
        )
        self.escape()
        self.verified = True


def match(url, l, kind):
    p = urlsplit(url)
    if p.scheme != "https":
        return False
    path = unquote(p.path).rstrip("/")
    if kind == "comments":
        return p.netloc == "studio.youtube.com" and path in (
            "/channel/" + l["channel"] + "/comments",
            "/channel/" + l["channel"] + "/comments/inbox",
        )
    return p.netloc == "www.youtube.com" and path in (
        f"/channel/{l['channel']}/posts",
        l["handle"].join(["/", "/posts"]),
        "/" + l["handle"] + "/community",
        "/channel/" + l["channel"] + "/community",
    )


@contextmanager
def opened(l, kind):
    worker.check(l)
    need(l["handle"] and l["name"] and l["active"], "Chưa gắn đủ thông tin kênh")
    profile = l["profile"]
    url = (
        "https://studio.youtube.com/channel/" + l["channel"] + "/comments/inbox"
        if kind == "comments"
        else "https://www.youtube.com/channel/" + l["channel"] + "/posts"
    )
    with studio.connection(profile, True) as b:

        def targets():
            tabs = b.call("Target.getTargets")["targetInfos"]
            return [p for p in tabs if p["type"] == "page" and match(p["url"], l, kind)]

        tabs = targets()
        need(len(tabs) <= 1, "Có nhiều tab cùng kênh")
        if tabs:
            tid = tabs[0]["targetId"]
            b.call("Target.activateTarget", {"targetId": tid})
        elif profile.startswith("chrome:"):
            name = profile.split(":", 1)[1]
            need(
                re.fullmatch(r"Profile [0-9]+|Default", name),
                "Profile Chrome không hợp lệ",
            )
            subprocess.Popen(
                [psutil.Process(b.pid).exe(), "--profile-directory=" + name, url]
            )
            tid = until(
                lambda: t[0]["targetId"] if len(t := targets()) == 1 else None,
                "Chưa mở được tab đúng kênh",
                30,
            )
        else:
            tid = b.call("Target.createTarget", {"url": url})["targetId"]
        sid = studio.attached(b, dict(targetId=tid))

        def ready():
            try:
                target = b.evaluate(
                    sid,
                    'document.hasFocus()&&document.visibilityState==="visible"&&document.readyState==="complete"?location.origin+location.pathname:""',
                )
                return target if match(target, l, kind) else None
            except studio.LocalError:
                return None

        exact = until(ready, "Không khớp địa chỉ kênh, tài khoản hoặc tiêu điểm", 30)
        w = studio.active_window(b, profile)
        w["url"] = exact
        u = CommunityUI(b, sid, w, studio.ui(b, sid, w, l).row)
        u.identify(kind)
        health(u)
        worker.check(l)
        yield u
