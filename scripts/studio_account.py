"""Select a channel through the visible YouTube account menu in one working tab."""

import json, re, time, subprocess, psutil

import studio as st
from studio_controls import STUDIO_STATE
from human_actions import check, until, LocalError
from visible_cursor import bind_to_ui

HOME = "https://studio.youtube.com/"
AVATAR = "ytcp-header :is(#avatar-btn,#account-button,#avatar,#avatar-button,#account-icon,#account-menu-button):not(:has(#avatar-btn,#account-button,#avatar,#avatar-button,#account-icon,#account-menu-button))"
STUDIO = re.compile(
    r"https://studio\.youtube\.com/channel/(UC[\w-]{22})(?:/videos/(?:short|upload)|/content)?/?"
)
SWITCH = ["Chuyển đổi tài khoản", "Chuyển tài khoản", "Switch account"]


def attr(u, s, expr):
    return u.js(
        "(e=>e?(" + expr + "):null)(document.querySelector(" + json.dumps(s) + "))"
    )


def reveal_option(u, s):
    for _ in range(16):
        if u.locate(s):
            return
        m = attr(
            u,
            s,
            """(()=>{let t=e.getBoundingClientRect(),p=e.parentElement;while(p&&p!==document.body&&!(p.scrollHeight>p.clientHeight+5&&['auto','scroll'].includes(getComputedStyle(p).overflowY)))p=p.parentElement;if(!p||p===document.body)return null;let b=p.getBoundingClientRect();return [b.left+b.width*.49,b.top+b.height*.47,t.top+t.height*.5-b.top-b.height*.5,p.scrollTop,p.scrollHeight]})()""",
        )
        check(m, "DROPDOWN_NOT_READY")

        u.scroll(m[0], m[1], max(-1850, min(1850, m[2])))
    raise ValueError("OPTION_OFFSCREEN")


def use_item(a, labels):
    s = st.select(
        a,
        "ytd-compact-link-renderer,yt-compact-link-renderer,yt-list-item-view-model,[role=menuitem],ytd-account-item-renderer,yt-account-item-renderer",
        "e.innerText.normalize('NFC').split('\\n').map(x=>x.trim()).some(t=>"
        + json.dumps(labels)
        + ".includes(t))",
    )
    if not a.locate(s):
        reveal_option(a, s)
    a.guard()
    a.click(s)
    time.sleep(1.15)


def choose_channel(a, l):
    a.guard()
    s = st.select(
        a,
        "ytd-account-item-renderer,yt-account-item-renderer",
        "[..."
        + json.dumps([l["name"], l["handle"]])
        + "].every(v=>e.innerText.normalize('NFC').split('\\n').map(t=>t.trim()).includes(v.normalize('NFC')))",
    )
    if not a.locate(s):
        reveal_option(a, s)
    a.guard()
    a.click(s)
    time.sleep(2)


def go_content(z, l):
    z.guard()
    s = st.select(
        z,
        "ytcp-navigation-drawer a,ytcp-navigation-drawer [role=link],ytcp-navigation-drawer [role=menuitem],ytcp-navigation-drawer #menu-item-1",
        """['Nội dung','Content'].includes(e.innerText.trim().normalize('NFC'))""",
    )
    z.click(s)
    base = "https://studio.youtube.com/channel/" + l["channel"]
    found = until(
        lambda: (
            t
            if (t := z.js("location.origin+location.pathname"))
            in (base + "/content", base + "/videos/upload", base + "/videos/short")
            else None
        ),
        "CONTENT_NOT_OPEN",
        24,
    )
    z.w["url"] = found
    z.guard()
    time.sleep(1)
    return z


def go_to_list(z, l):
    expected = (
        "https://studio.youtube.com/channel/"
        + l["channel"]
        + "/videos/"
        + ("short" if l["kind"] == "short" else "upload")
    )
    if z.w["url"] != expected:
        labels = (
            ["Shorts", "Video ngắn", "Video Shorts"]
            if l["kind"] == "short"
            else ["Video", "Videos"]
        )
        s = st.select(
            z,
            "[role=tab],tp-yt-paper-tab,ytcp-tab,yt-tab-shape",
            "e.innerText.normalize('NFC').trim().split('\\n').some(t=>"
            + json.dumps(labels)
            + ".includes(t.trim()))",
        )
        z.click(s)
        until(
            lambda: z.js("location.origin+location.pathname") == expected,
            "CONTENT_TAB_MISMATCH",
            16,
        )
        z.w["url"] = expected
    z.guard()
    z.verify_identity()
    return z


def read_state(b, sid):
    try:
        return b.evaluate(sid, STUDIO_STATE)
    except LocalError as exc:
        if str(exc) in ("STUDIO_READ_FAILED", "CHROME_COMMAND_FAILED"):
            return None
        raise


def ready_state(b, sid, target=None):
    state = read_state(b, sid)
    if not state:
        return None
    check(not state["reauth"], "GOOGLE_REAUTH_REQUIRED")
    if not (state["visible"] and state["focused"]):
        return None
    path = STUDIO.fullmatch(state["url"])
    if not path or (target and path[1] != target):
        return None
    check(not state["dialog"], "CLOSE_ACTIVE_DIALOG")
    return state["url"]


def working_tab(b, l):
    """Use one Studio tab in the requested profile, never navigate to a channel URL."""
    profile = l["profile"]
    saved = getattr(b, "_working_tabs", {})
    if profile in saved:
        sid = saved[profile]
        check(ready_state(b, sid), "TAB_OR_FOCUS_CHANGED")
        return sid

    def pages():
        return [
            p for p in b.call("Target.getTargets")["targetInfos"] if p["type"] == "page"
        ]

    items = pages()
    local = profile.startswith("chrome:")
    try:
        st.active_window(b, profile)
        active = True
    except LocalError:
        active = False
    studio_pages = [
        p for p in items if STUDIO.fullmatch(p["url"].split("?")[0].split("#")[0])
    ]
    if active:
        for p in studio_pages:
            sid = st.attached(b, p)
            if ready_state(b, sid):
                return sid
            b.call("Target.detachFromTarget", {"sessionId": sid})
    if not local and studio_pages:
        check(len(studio_pages) == 1, "STUDIO_TAB_AMBIGUOUS")
        b.call("Target.activateTarget", {"targetId": studio_pages[0]["targetId"]})
        return st.attached(b, studio_pages[0])
    if not local:
        return st.attached(b, b.call("Target.createTarget", {"url": HOME}))
    name = profile.split(":", 1)[1]
    check(re.fullmatch(r"Profile [0-9]+|Default", name), "INVALID_PROFILE")
    seen = {p["targetId"] for p in items}
    subprocess.Popen([psutil.Process(b.pid).exe(), "--profile-directory=" + name, HOME])

    def fresh():
        matches = [
            p
            for p in pages()
            if p["targetId"] not in seen and p["url"].startswith(HOME)
        ]
        return matches[0] if len(matches) == 1 else None

    return st.attached(b, until(fresh, "STUDIO_NOT_READY", 30))


def studio_view(b, sid, l, target=None):
    url = until(
        lambda: ready_state(b, sid, target),
        "SWITCH_UNCONFIRMED" if target else "STUDIO_NOT_READY",
        38,
    )
    w = st.active_window(b, l["profile"])
    w["url"] = url
    ui = st.ui(b, sid, w, l)
    ui.guard()
    until(lambda: ui.locate(AVATAR), "AVATAR_MISSING", 24)
    bind_to_ui(ui)
    return ui


def switch_channel(ui, l):
    ui.guard()
    check(not ui.progress(), "MODAL_OPEN")
    ui.click(AVATAR)
    time.sleep(0.8)
    use_item(ui, SWITCH)
    choose_channel(ui, l)
    return studio_view(ui.browser, ui.session, l, l["channel"])


def from_studio(b, l):
    sid = working_tab(b, l)
    ui = studio_view(b, sid, l)
    if not hasattr(b, "_working_tabs"):
        b._working_tabs = {}
    b._working_tabs[l["profile"]] = sid
    if STUDIO.fullmatch(ui.w["url"])[1] != l["channel"]:
        ui = switch_channel(ui, l)
    check(STUDIO.fullmatch(ui.w["url"])[1] == l["channel"], "WRONG_ACCOUNT")
    if ui.w["url"].rstrip("/") == HOME + "channel/" + l["channel"]:
        go_content(ui, l)
    return go_to_list(ui, l)
