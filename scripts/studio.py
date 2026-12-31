"""A worker owns one foreground Studio session at a time."""

from studio_controls import (
    ChromeSession,
    require_foreground,
    LocalError,
    check,
    until,
    verify_list,
    DraftUI,
    urlsplit,
    re,
    Path,
    json,
    time,
)
from human_actions import Editor, canonical, native_file
import gpm
import queue_jobs as q
import management as mg
from store import now, need
from datetime import datetime, timedelta
import win32gui, win32process, psutil
from contextlib import ExitStack, contextmanager, nullcontext
from contextvars import ContextVar

D = "ytcp-uploads-dialog "


def location(port):
    obj = gpm.request(port, "/json/version", timeout=3)
    url = urlsplit(obj["webSocketDebuggerUrl"])
    need(
        url.hostname in ("127.0.0.1", "localhost")
        and url.port == port
        and re.fullmatch(r"/devtools/browser/[a-fA-F0-9-]{36}", url.path),
        "CDP endpoint không hợp lệ",
    )
    return url.path


def listener(port):
    ids = {
        a.pid
        for a in psutil.net_connections(kind="tcp")
        if a.status == "LISTEN"
        and a.laddr.port == port
        and a.laddr.ip in ("127.0.0.1", "::1")
    }
    need(len(ids) == 1 and None not in ids, "Không xác minh được tiến trình CDP")
    return ids.pop()


_batch = ContextVar("studio_upload_batch", default=None)


@contextmanager
def batch_connections():
    """Keep an approved local browser connection only for this worker run."""
    with ExitStack() as stack:
        token = _batch.set((stack, {}))
        try:
            yield
        finally:
            _batch.reset(token)


def connection(profile, start=False):
    if profile.startswith("chrome:"):
        scope = _batch.get()
        if scope is None:
            return ChromeSession()
        stack, sessions = scope
        if profile not in sessions:
            sessions[profile] = stack.enter_context(ChromeSession())
        # Reuse only the transport. Each job still verifies its tab and channel.
        return nullcontext(sessions[profile])
    c = gpm.Client()
    pid = c.resolve(profile)["id"]
    info = c.start(pid) if start else gpm.scan_gpm_browser_processes(False).get(pid)
    need(info and info["cdp_port"], "Cần mở profile GPM có CDP")
    port = info["cdp_port"]
    need(info["root_pid"] == listener(port), "Không khớp tiến trình GPM")
    return ChromeSession((port, location(port), info["root_pid"]))


def active_window(browser, profile):
    h = win32gui.GetForegroundWindow()
    check(
        win32gui.GetClassName(h) == "Chrome_WidgetWin_1"
        and win32process.GetWindowThreadProcessId(h)[1] == browser.pid,
        "PROFILE_NOT_FOREGROUND",
    )
    w = dict(hwnd=h, pid=browser.pid)
    require_foreground({"profile_dir": profile}, w)
    return w


def attached(b, page):
    return b.call(
        "Target.attachToTarget", {"targetId": page["targetId"], "flatten": True}
    )["sessionId"]


def live(profile):
    with connection(profile) as b:
        result = []
        for page in b.pages():
            match = re.match(
                r"https://studio\.youtube\.com/channel/(UC[\w-]{22})(?:[/?#]|$)",
                page["url"],
            )
            if not match:
                continue
            if profile.startswith("chrome:"):
                active_window(b, profile)
            sid = attached(b, page)
            info = b.evaluate(
                sid,
                """(()=>({name:document.querySelector('ytcp-navigation-drawer #channel-name,ytcp-header #channel-name,#channel-name')?.innerText?.trim()||'',focus:document.hasFocus(),path:location.pathname}))()""",
            )
            if profile.startswith("chrome:") and not info["focus"]:
                continue
            if info["path"].startswith("/channel/" + match[1]):
                result.append(dict(channel=match[1], **info))
        return result


def ui(b, sid, w, l):
    row = dict(
        channel_id=l["alias"],
        profile_dir=l["profile"],
        youtube_channel_id=l["channel"],
        channel_handle=l["handle"],
        youtube_channel_name=l["name"],
        studio_url="https://studio.youtube.com/channel/" + l["channel"],
    )
    return DraftUI(b, sid, w, row)


@contextmanager
def enter(l):
    profile = l["profile"]
    check(l["active"] and l["handle"] and l["name"], "LINK_INCOMPLETE")
    with connection(profile, True) as b:
        from studio_account import from_studio
        from visible_cursor import continuous_pointer

        with continuous_pointer():
            yield from_studio(b, l)


def current(u, j):
    p = u.progress()
    check(p and p["id"] and p["id"] == j["vid"], "VIDEO_ID_CHANGED")
    return p


def stage(j, state, text):
    q.change(j["id"], state, text, j["vid"] or None)


def status_text(u):
    return u.js(
        "document.querySelector('ytcp-uploads-dialog')?.innerText.normalize('NFC')||''"
    )


def reveal(u, selector):
    for _ in range(18):
        u.guard()
        if u.locate(selector):
            return
        pt = u.js(
            """(()=>{let e=document.querySelector(SEL),d=document.querySelector('ytcp-uploads-dialog #description-textarea');if(!e||!d)return null;let r=e.getBoundingClientRect(),q=d.getBoundingClientRect();return [q.left+q.width*.68,innerHeight*.57,r.y+r.height/2-innerHeight*.5]})()""".replace(
                "SEL", json.dumps(selector)
            )
        )
        check(pt, "CONTROL_UNAVAILABLE " + selector)
        u.scroll(pt[0], pt[1], max(-530, min(530, pt[2])))
    raise LocalError("OFFSCREEN " + selector)


def receive(u, j, l):
    inv = until(
        lambda: inv if (inv := u.inventory())["complete"] else None,
        "LIST_INCOMPLETE",
        22,
    )
    if j["vid"]:
        check(
            any(
                x["id"] == j["vid"]
                and x["title"] == j["title"]
                and x["visibility"] in ("Bản nháp", "Draft")
                for x in inv["rows"]
            ),
            "NOT_DRAFT",
        )
        s = select(
            u,
            "ytcp-video-row",
            "[...e.querySelectorAll('a,img')].some(a=>(a.href||a.src||'').includes("
            + json.dumps(j["vid"])
            + "))",
        )
        u.menu_item(
            ["Chỉnh sửa bản nháp", "Edit draft"],
            "document.querySelector(" + json.dumps(s) + ")",
        )
        until(
            lambda: (u.progress() or {}).get("id") == j["vid"], "DRAFT_UNCONFIRMED", 25
        )
    else:
        p = Path(j["path"])
        check(
            p.resolve().is_relative_to(Path(l["folder"]).resolve())
            and q.sha(p) == j["sha"]
            and q.metadata(p) == q.normal_meta(json.loads(j["meta"])),
            "FILE_CHANGED",
        )
        verify_list(inv, {"title": j["title"], "file": j["path"]})
        stage(j, "CHECKING", "Mở hộp thoại chọn video")
        u.menu_item(["Tạo", "Create"], "document.querySelector('ytcp-header')")
        u.menu_item(["Tải video lên", "Upload videos", "Upload video"])
        u.click(D + "#select-files-button")

        def submit():
            check(q.sha(p) == j["sha"], "FILE_CHANGED")
            stage(j, "SUBMITTING", "Đã xác minh đường dẫn, chờ ID video")

        native_file(u.w, p, submit)
        time.sleep(1)
        j["vid"] = until(
            lambda: (u.progress() or {}).get("id"), "VIDEO_ID_PENDING", 110
        )
    stage(j, "UPLOADING", "Đã nhận ID " + j["vid"])


def edit(u, j, l):
    meta = json.loads(j["meta"])
    for key in ("title", "description"):
        meta[key] = canonical(meta[key])
    for i, key in enumerate(("title", "description")):
        if current(u, j)["fields"][i] != meta[key]:
            s = D + "#" + key + "-textarea #textbox"
            reveal(u, s)
            stage(j, "UPLOADING", "Nhập tiêu đề" if key == "title" else "Nhập mô tả")
            u.field(s, meta[key])
    if u.locate(D + "#title-textarea #textbox"):
        u.click(D + "#title-textarea #textbox")
    stage(j, "UPLOADING", "Xác minh đối tượng người xem")
    check(l["kids"] in ("yes", "no"), "MISSING_AUDIENCE")
    choice = "VIDEO_MADE_FOR_KIDS_" + ("MFK" if l["kids"] == "yes" else "NOT_MFK")
    s = D + '[name="' + choice + '"][role=radio]'
    if not u.js("document.querySelector(" + json.dumps(s) + ")?.ariaChecked==='true'"):
        reveal(u, s)
        u.click(s)
    check(
        u.js("document.querySelector(" + json.dumps(s) + ")?.ariaChecked==='true'"),
        "AUDIENCE_UNCONFIRMED",
    )
    stage(j, "UPLOADING", "Đối chiếu thẻ video")
    # None preserves the upload defaults. An explicit list replaces them.
    u.tags(meta["tags"] or None)
    if meta.get("studio_details"):
        from studio_details import apply_details

        stage(j, "UPLOADING", "Đối chiếu cài đặt nâng cao của video")
        apply_details(u, j, meta["studio_details"])
    previous = None
    for _ in range(1800):
        state = current(u, j)
        check(state["fields"] == [meta["title"], meta["description"]], "FIELD_MISMATCH")
        if state["saved"] and state["clear"]:
            return
        msg = re.search(
            r"(?:Đang tải lên|Đang xử lý|Uploading|Processing)[^\n]{0,45}?\d{1,3}\s*%",
            status_text(u),
            re.I,
        )
        detail = msg[0] if msg else "Chờ Studio lưu và kiểm tra video"
        if previous != detail:
            stage(j, "UPLOADING", detail)
            previous = detail
        time.sleep(2)
    raise LocalError("CHECKS_OR_SAVE_PENDING")


def select(u, css, expr="true"):
    js = """(()=>{let arr=[...document.querySelectorAll(CSS)].filter(e=>e.getClientRects().length&&(EXP));arr=arr.filter(e=>!arr.some(x=>x!==e&&e.contains(x)));if(arr.length!==1)return null;let e=arr[0],p=[];while(e&&e!==document.body){p.unshift(e.localName+':nth-child('+([...e.parentElement.children].indexOf(e)+1)+')');e=e.parentElement}return 'body>'+p.join('>')})()""".replace(
        "CSS", json.dumps(css)
    ).replace("EXP", expr)
    return until(lambda: u.js(js), "MISSING " + css, 7)


def schedule(u, j):
    t = datetime.fromisoformat(j["slot"])
    date = f"{t.day} thg {t.month}, {t.year}"
    clock = t.strftime("%H:%M")

    def read_time():
        current(u, j)
        value = u.js(
            """(()=>{let d=document.querySelector('ytcp-uploads-dialog'),s=d.querySelector('#second-container'),b=d.querySelector('#done-button');return [s.querySelector('#datepicker-trigger')?.innerText.trim(),s.querySelector('#time-of-day-container input')?.value,b?.innerText.trim(),(b?.querySelector('button')?.disabled?'true':b?.getAttribute('aria-disabled')),s.innerText.normalize('NFC').includes('Video sẽ ở chế độ riêng tư trước khi xuất bản'),new Date().getTimezoneOffset(),s.querySelector('#timezone-select-button')?.innerText.trim(),[...d.querySelectorAll('[aria-invalid=true],[role=alert]')].filter(e=>e.getClientRects().length&&e.innerText.trim()).length]})()"""
        )

        if isinstance(value[1], str):
            value[1] = value[1].strip()
        return value

    if not u.locate(D + "#datepicker-trigger"):
        for s in [
            "#second-container-expand-button",
            "#second-container #expand-button",
            "#second-container [aria-expanded=false]",
            "#second-container #visibility-title",
        ]:
            if u.locate(D + s):
                u.click(D + s)
                break
        else:
            u.menu_item(
                ["Lên lịch", "Đặt lịch", "Lên lịch đăng"],
                "document.querySelector('ytcp-uploads-dialog #second-container')",
            )
    if read_time()[0] != date:
        u.click(D + "#datepicker-trigger")
        expr = (
            "e.innerText.trim()==="
            + json.dumps(str(t.day))
            + "&&e.closest('[role=listitem]')?.innerText.toUpperCase().includes("
            + json.dumps(f"THG {t.month} {t.year}")
            + ")&&!e.matches('[disabled],[aria-disabled=true]')"
        )
        s = select(u, "ytcp-date-picker .calendar-day", expr)
        for _ in range(42):
            if u.locate(s):
                break
            a = u.js(
                """(()=>{let e=document.querySelector(SEL);if(!e)return null;let r=e.getBoundingClientRect(),p=e.parentElement;while(p&&p!==document.body&&!(p.scrollHeight>p.clientHeight+4&&['scroll','auto'].includes(getComputedStyle(p).overflowY)))p=p.parentElement;if(!p||p===document.body)return null;let b=p.getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2,r.y-b.y-b.height/2]})()""".replace(
                    "SEL", json.dumps(s)
                )
            )
            check(a, "DATE_NOT_VISIBLE")
            u.scroll(a[0], a[1], min(700, max(-700, a[2])))
        check(select(u, "ytcp-date-picker .calendar-day", expr) == s, "DATE_CHANGED")
        u.click(s)
    if read_time()[1] != clock:
        u.click(D + "#time-of-day-container input")
        with Editor(u, D + "#time-of-day-container input") as editor:
            editor.type_text(clock)
            check(read_time()[1] == clock, "TIME_READBACK")
            editor.special("Enter", "Enter", 13)
        time.sleep(0.8)
        # Some Studio versions leave the suggestions over the confirm button.
        if not u.locate(D + "#done-button") and u.js(
            r"""(()=>{const dialog=document.querySelector('ytcp-uploads-dialog');
            const input=dialog.querySelector('#time-of-day-container input');
            const button=dialog.querySelector('#done-button');
            if(!button||document.activeElement!==input)return false;
            const r=button.getBoundingClientRect();
            return document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.localName==='tp-yt-iron-overlay-backdrop'
              && [...document.querySelectorAll('tp-yt-paper-dialog [role=listbox],tp-yt-paper-listbox')].some(
                e=>e.getClientRects().length && e.innerText.split('\n').some(x=>x.trim()===input.value.trim()));
            })()"""
        ):
            u.escape()
    # When Enter leaves the time editor focused, Studio may retain the old
    # validation error until blur. Only Tab out of that exact editor once.
    left_editor = False
    deadline = time.monotonic() + 24
    while True:
        state = read_time()
        check(
            state[:2] == [date, clock]
            and state[4:7] == [True, -420, "Múi giờ"]
            and t > now() + timedelta(minutes=1),
            "DATE_TIME_OR_ZONE",
        )
        if (state[7] or state[3] == "true") and not left_editor:
            field = D + "#time-of-day-container input"
            if u.js(
                "document.activeElement===document.querySelector("
                + json.dumps(field)
                + ")"
            ):
                with Editor(u, field) as editor:
                    editor.special("Tab", "Tab", 9)
                left_editor = True
                time.sleep(0.35)
                continue
        if state[7]:
            reason = "Studio vẫn báo lỗi ngày giờ · " + date + " " + clock
        elif state[3] == "true" or state[2] != "Lên lịch":
            reason = "Studio chưa bật nút Lên lịch · " + clock
        elif u.locate(D + "#done-button"):
            return
        else:
            reason = "Không thể bấm nút Lên lịch · " + clock
        if time.monotonic() >= deadline:
            raise LocalError(reason)
        time.sleep(0.35)


def confirm(u, j, receipt=""):
    mode = j["mode"]
    vid = j["vid"]
    labels = {
        "DRAFT": ["Bản nháp", "Draft"],
        "PRIVATE": ["Riêng tư", "Private"],
        "PUBLIC": ["Công khai", "Public"],
        "UNLISTED": ["Không công khai", "Unlisted"],
        "SCHEDULED": ["Đã lên lịch", "Scheduled"],
    }

    def row():
        return next(
            (
                x
                for x in u.inventory()["rows"]
                if x.get("id") == vid
                and x.get("title") == j["title"]
                and x.get("visibility") in labels[mode]
            ),
            None,
        )

    until(row, "CHECK_ROW", 32)
    if mode == "SCHEDULED":
        t = datetime.fromisoformat(j["slot"])
        when = t.strftime("%H:%M") + f" {t.day} tháng {t.month}, {t.year}"
        if vid not in receipt or when not in receipt:
            s = select(
                u,
                "ytcp-video-row .tablecell-visibility",
                "[...e.closest('ytcp-video-row').querySelectorAll('a,img')].some(a=>(a.href||a.src||'').includes("
                + json.dumps(vid)
                + "))",
            )
            u.hover(s)
            # Accept only a tooltip linked to the exact visibility cell.
            until(
                lambda: u.js(
                    r"""(([sel,stamp,id])=>{
              let cell=document.querySelector(sel);
              if(!cell||![...cell.closest('ytcp-video-row').querySelectorAll('a,img')].some(a=>(a.href||a.src||'').includes(id)))return false;
              const items=[cell,...cell.querySelectorAll('*')];
              for(const e of items){
                if([e.title,e.ariaLabel].some(t=>t&&t.includes(stamp)))return true;
                for(const ref of (e.getAttribute('aria-describedby')||'').split(/\s+/)){
                  const desc=document.getElementById(ref);
                  if(desc?.innerText.includes(stamp))return true
                }
              }
              return cell.innerText.includes(stamp)
            })("""
                    + json.dumps([s, when, vid])
                    + ")"
                ),
                "TIME_NOT_CONFIRMED",
                6,
            )
    stage(j, mode, "Đã xác minh trong Studio · " + vid)
    q.after_confirmation(j["alias"])


def finish(u, j):
    mode = j["mode"]
    vid = j["vid"]
    state = current(u, j)
    check(state["saved"] and state["clear"], "NOT_SAVED")
    if mode == "DRAFT":
        s = D + "#ytcp-uploads-dialog-close-button"
        if not u.locate(s):
            s = D + "#close-button"
        if not u.locate(s):
            s = select(
                u,
                "ytcp-uploads-dialog button",
                "[e.ariaLabel,e.title].some(t=>['Lưu và đóng','Save and close','Đóng','Close'].includes(t))",
            )
        stage(j, "SAVING", "Lưu bản nháp")
        u.click(s)
        return confirm(u, j)
    u.click(D + "#step-badge-3")
    time.sleep(0.65)
    if mode == "SCHEDULED":
        stage(j, "UPLOADING", "Chọn và kiểm tra ngày giờ đăng")
        schedule(u, j)
    else:
        s = D + '[role=radio][name="' + mode + '"]'
        if not u.locate(s) and u.locate(D + "#first-container-expand-button"):
            u.click(D + "#first-container-expand-button")
        u.click(s)
        check(
            u.js("document.querySelector(" + json.dumps(s) + ")?.ariaChecked==='true'"),
            "VISIBILITY_NOT_MATCHED",
        )
        check(
            not u.js(
                "!!document.querySelector('ytcp-uploads-dialog [name=PREMIERE][aria-checked=true]')"
            ),
            "PREMIERE",
        )
    check(current(u, j)["clear"] and j["title"] in status_text(u), "FINAL_ID_OR_CHECK")
    button = u.js(
        "document.querySelector('ytcp-uploads-dialog #done-button')?.innerText.trim()"
    )
    wanted = {
        "SCHEDULED": ["Lên lịch"],
        "PUBLIC": ["Xuất bản", "Đăng", "Publish"],
        "PRIVATE": ["Lưu", "Save"],
        "UNLISTED": ["Lưu", "Save"],
    }
    check(button in wanted[mode], "UNEXPECTED_BUTTON")
    stage(j, "SAVING", "Chờ xác nhận " + mode)
    u.click(D + "#done-button")
    time.sleep(2)
    receipt = ""
    for _ in range(14):
        txt = u.js("document.querySelector('ytcp-video-share-dialog')?.innerText||''")
        if vid in txt and j["title"] in txt:
            receipt = txt
            u.click(
                select(
                    u,
                    "ytcp-video-share-dialog button",
                    "['Đóng','Close'].includes(e.innerText.trim())",
                )
            )
            break
        if any(r["id"] == vid for r in u.inventory()["rows"]) and not u.progress():
            break
        time.sleep(1)
    confirm(u, j, receipt)


def execute(j, l):
    need(j["channel"] == l["channel"] and l["active"], "Liên kết đã thay đổi")
    mg.check_new(j)
    if j["mode"] == "SCHEDULED":
        need(
            datetime.fromisoformat(j["slot"]) > now() + timedelta(minutes=1),
            "Hẹn giờ đã quá gần hoặc quá hạn",
        )
    j["title"] = canonical(j["title"])
    with enter(l) as u:
        receive(u, j, l)
        edit(u, j, l)
        finish(u, j)


def reconcile(j, l):
    need(
        (
            j["state"]
            in ("SCHEDULED", "REVIEW", "SUBMITTING", "SAVING", "UPLOADING", "CHECKING")
            or (j["state"] in mg.FINAL and not mg.recorded(j["channel"], j["sha"]))
        )
        and j["vid"]
        and j["channel"] == l["channel"],
        "Cần ID video đã ghi nhận trong Skill",
    )
    j["title"] = canonical(j["title"])
    with enter(l) as u:
        inv = until(
            lambda: inv if (inv := u.inventory())["complete"] else None,
            "LIST_INCOMPLETE",
            20,
        )
        if any(
            x["id"] == j["vid"]
            and x["title"] == j["title"]
            and x["visibility"] in ("Bản nháp", "Draft")
            for x in inv["rows"]
        ):
            j["mode"] = "DRAFT"
        if j["mode"] == "SCHEDULED" and any(
            x["id"] == j["vid"]
            and x["title"] == j["title"]
            and x["visibility"] in ("Công khai", "Public")
            for x in inv["rows"]
        ):
            j["mode"] = "PUBLIC"
        confirm(u, j)
