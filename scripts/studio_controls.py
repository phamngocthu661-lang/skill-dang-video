"""Focused Chromium control and native file chooser for Studio."""

import json, os, re, time
from pathlib import Path
from urllib.parse import urlsplit
from human_actions import Editor, HumanActions, LocalError, canonical, check, until
import win32gui, win32process


def user_data():
    return Path(os.environ["LOCALAPPDATA"]) / "Google" / "Chrome" / "User Data"


def endpoint():
    # A DevToolsActivePort file can outlive Chrome. Never probe arbitrary ports.
    try:
        port_text, path = (
            (user_data() / "DevToolsActivePort").read_text("ascii").splitlines()
        )
        port = int(port_text)
    except (ValueError, OSError) as exc:
        raise LocalError("CHROME_DEBUG_NOT_ENABLED") from exc
    if not 1 <= port <= 65535 or not re.fullmatch(
        r"/devtools/browser/[a-fA-F0-9-]{36}", path
    ):
        raise LocalError("INVALID_LOCAL_ENDPOINT")
    from studio import listener

    pid = listener(port)
    if not pid:
        raise LocalError("CHROME_NOT_LISTENING")
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        raise LocalError("CHROME_PID_UNVERIFIED")
    try:
        buf = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buf))
        if not kernel.QueryFullProcessImageNameW(
            wintypes.HANDLE(handle), 0, buf, ctypes.byref(size)
        ):
            raise LocalError("CHROME_PID_UNVERIFIED")
        allowed = [
            Path(os.environ[k]) / "Google/Chrome/Application/chrome.exe"
            for k in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)")
            if k in os.environ
        ]
        if Path(buf.value) not in allowed:
            raise LocalError("CHROME_PID_UNVERIFIED")
    finally:
        kernel.CloseHandle(wintypes.HANDLE(handle))
    return port, path, pid


class ChromeSession:
    """One local browser socket. Detaching must never close a user tab."""

    def __init__(self, info=None):
        import websocket

        self.port, path, self.pid = info or endpoint()
        self.seq = 0
        try:
            self.ws = websocket.create_connection(
                f"ws://127.0.0.1:{self.port}{path}",
                timeout=85,
                http_no_proxy=["127.0.0.1"],
                redirect_limit=0,
                suppress_origin=True,
            )
        except (websocket.WebSocketException, OSError) as exc:
            raise LocalError("CHROME_CONNECTION_PENDING_OR_FAILED") from exc

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.ws.close(timeout=1)

    def call(self, method, params=None, session=None):
        self.seq += 1
        request = {"id": self.seq, "method": method, "params": params or {}}
        if session:
            request["sessionId"] = session
        self.ws.send(json.dumps(request))
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            self.ws.settimeout(max(0.1, deadline - time.monotonic()))
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.seq and msg.get("sessionId") == session:
                if "error" in msg:
                    raise LocalError("CHROME_COMMAND_FAILED")
                return msg["result"]
        raise LocalError("CHROME_TIMEOUT")

    def pages(self):
        return [
            p
            for p in self.call("Target.getTargets")["targetInfos"]
            if p["type"] == "page" and is_studio(p["url"])
        ]

    def evaluate(self, session, script):
        response = self.call(
            "Runtime.evaluate", {"expression": script, "returnByValue": True}, session
        )
        if "exceptionDetails" in response or "value" not in response["result"]:
            raise LocalError("STUDIO_READ_FAILED")
        return response["result"]["value"]


def is_studio(url):
    parsed = urlsplit(url)
    return parsed.scheme == "https" and parsed.netloc == "studio.youtube.com"


def window_profile(hwnd):
    try:
        import pywintypes
        from win32com.propsys import propsys, pscon
    except ImportError as exc:
        raise LocalError("PYWIN32_REQUIRED") from exc
    try:
        store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
        appid = str(store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue())
        cmd = str(store.GetValue(pscon.PKEY_AppUserModel_RelaunchCommand).GetValue())
    except (pywintypes.com_error, pywintypes.error) as exc:
        raise LocalError("PROFILE_WINDOW_UNVERIFIED") from exc
    # Check the directory switch as well as the shell identity, never the display name alone.
    m = re.search(
        r'(?:^|[ "])--profile-directory="?(Profile [0-9]+|Default)(?="| |$)', cmd
    )
    if not m or appid != "Chrome.UserData." + m[1].replace(" ", ""):
        raise LocalError("PROFILE_WINDOW_UNVERIFIED")
    return m[1]


def require_foreground(row, w):
    h = w["hwnd"]
    if (
        win32gui.GetForegroundWindow() != h
        or win32process.GetWindowThreadProcessId(h)[1] != w["pid"]
    ):
        raise LocalError("PROFILE_NOT_FOREGROUND")
    if (
        row["profile_dir"].startswith("chrome:")
        and window_profile(h) != row["profile_dir"].split(":", 1)[1]
    ):
        raise LocalError("PROFILE_WINDOW_UNVERIFIED")


STUDIO_STATE = """(() => {
 const visible = s => Array.from(document.querySelectorAll(s)).some(e=>e.getClientRects().length);
 return {url:location.origin+location.pathname,visible:document.visibilityState==='visible',focused:document.hasFocus(),
   dialog:visible('ytcp-uploads-dialog, ytcp-video-metadata-editor, [role="dialog"], dialog[open]'),
   reauth:/Xác minh danh tính|Verify your identity|Verify it.s you/i.test(document.body.innerText)};
})()"""


def norm(s):
    return " ".join(canonical(s).casefold().split())


def verify_list(snapshot, meta):
    rows = snapshot["rows"]
    check(snapshot["complete"] and (rows or snapshot["empty"]), "LIST_INCOMPLETE")
    targets = {norm(meta["title"]), norm(Path(meta["file"]).stem)}
    for item in rows:
        check(item["title"] and item["id"], "UNKNOWN_STUDIO_ROW")
        check(norm(item["title"]) not in targets, "DUPLICATE_IN_STUDIO_" + item["id"])


class DraftUI(HumanActions):
    def __init__(self, browser, session, w, row):
        self.browser, self.session, self.w, self.row = browser, session, w, row
        self.verified = False

    def call(self, method, params):
        return self.browser.call(method, params, self.session)

    def js(self, expr):
        return self.browser.evaluate(self.session, expr)

    def guard(self):
        require_foreground(self.row, self.w)
        state = self.js(r"""(()=>({url:location.origin+location.pathname,focus:document.hasFocus()&&document.visibilityState==='visible',
        challenge: /Xác minh danh tính|Verify your identity|Verify it.s you/i.test(document.body.innerText),
        size:[innerWidth,innerHeight]}))()""")
        check(not state["challenge"], "GOOGLE_REAUTH_REQUIRED")
        check(state["url"] == self.w["url"] and state["focus"], "TAB_OR_FOCUS_CHANGED")
        return state["size"]

    def menu_item(self, labels, scope="document"):
        code = r"""(()=>{const root=SCOPE;if(!root)return null;
        const all=[...root.querySelectorAll('button,ytcp-button,ytcp-ve,ytcp-text-menu-item,ytcp-account-item,ytcp-menu-item,tp-yt-paper-item,[role=menuitem],[role=button],ytd-compact-link-renderer,yt-compact-link-renderer,yt-formatted-string,span,div')].filter(e=>e.getClientRects().length&&[e.innerText,e.ariaLabel,e.title].some(t=>t&&LABELS.includes(t.trim())));
        const items=all.filter(e=>!all.some(x=>x!==e&&e.contains(x)));
        if(items.length!==1)return null;
        const action=items[0].closest('button,[role=menuitem],tp-yt-paper-item,ytcp-text-menu-item,[role=button]');
        let e=action&&root.contains(action)?action:items[0],path=[];
        if(e.closest('[disabled],[aria-disabled=true]'))return null;
        while(e&&e!==document.body){path.unshift(e.localName+':nth-child('+([...e.parentElement.children].indexOf(e)+1)+')');e=e.parentElement}return 'body>'+path.join('>')})()""".replace(
            "SCOPE", scope
        ).replace("LABELS", json.dumps(labels))
        sel = until(lambda: self.js(code), "MENU_ITEM_MISSING", 4)
        check(self.js(code) == sel, "MENU_CHANGED")
        self.click(sel)

    def verify_identity(self):
        self.guard()
        check(
            not self.js(
                "!!document.querySelector('ytcp-uploads-dialog, ytcp-video-metadata-editor')"
            ),
            "MODAL_OPEN",
        )
        self.click(
            "ytcp-header :is(#avatar-btn,#account-button,#avatar,#avatar-button,#account-icon,#account-menu-button):not(:has(#avatar-btn,#account-button,#avatar,#avatar-button,#account-icon,#account-menu-button))"
        )
        lines = until(
            lambda: self.js(
                r"""(()=>{let e=[...document.querySelectorAll('ytd-active-account-header-renderer,ytcp-account-section,yt-multi-page-menu-section-renderer,ytcp-account-menu,#account-menu,ytcp-account-info,ytcp-account-header-renderer,tp-yt-iron-dropdown,ytcp-popup-container')].find(e=>e.getClientRects().length&&e.innerText.includes('@'));return e?e.innerText.split('\n').map(s=>s.trim()):null})()"""
            ),
            "HANDLE_UNVERIFIED",
        )
        check(
            canonical(self.row["channel_handle"]) in [canonical(v) for v in lines]
            and canonical(self.row["youtube_channel_name"])
            in [canonical(v) for v in lines],
            "WRONG_ACCOUNT",
        )
        self.guard()
        self.escape()
        self.verified = True

    def inventory(self):
        self.guard()
        return self.js(r"""(()=>{
        const rows=[...document.querySelectorAll('ytcp-video-row')].map(e=>({
        title:e.querySelector('#video-title')?.innerText.normalize('NFC').trim(),
        id:e.querySelector('a[href*="/video/"]')?.href.match(/\/video\/([\w-]{11})/)?.[1]||e.querySelector('img')?.src.match(/\/vi(?:_webp)?\/([\w-]{11})\//)?.[1],
        visibility:e.querySelector('.tablecell-visibility,ytcp-video-visibility-cell,#visibility-label')?.innerText.trim()||e.innerText.split('\n').map(x=>x.trim()).find(x=>['Bản nháp','Draft'].includes(x))}));
        const empty=!rows.length&&/No content available|No videos|Không có nội dung|Chưa có video|Không có video/i.test(document.body.innerText);
        const count=document.querySelector('ytcp-table-footer')?.innerText||'';
        const total=count.match(/(?:of|trên|trong số|\/)\s*(\d+)\s*$/i);
        const filtered=[...document.querySelectorAll('ytcp-filter-bar ytcp-chip,ytcp-filter-bar [selected]')].some(e=>e.getClientRects().length);
        return {rows,empty,complete:!filtered&&(empty||!!total&&Number(total[1])===rows.length)}
        })()""")

    def field(self, selector, value):
        value = canonical(value)
        self.click(selector)

        def read():
            return self.js(
                "(()=>{const e=document.querySelector("
                + json.dumps(selector)
                + ");return e===document.activeElement?(e.isContentEditable?e.innerText:e.value).normalize('NFC').trim():null})()"
            )

        check(read() is not None, "WRONG_EDITOR")
        if read() != value:
            self.write(selector, value)
        check(read() == value, "FIELD_MISMATCH")

    def tags(self, tags):
        selector = "ytcp-uploads-dialog #tags-container input#text-input"
        if tags is None:
            self.guard()
            pending = self.js("document.querySelector(" + json.dumps(selector) + ")?.value || ''")
            check(not pending, "TAG_INPUT_UNFINISHED")
            return
        tags = [canonical(t) for t in tags]

        def reveal(target):
            for _ in range(16):
                if self.locate(target):
                    return
                self.guard()
                pos = self.js(
                    """(s=>{
                  const el=document.querySelector(s),d=document.querySelector('ytcp-uploads-dialog #description-textarea');
                  if(!d)return null;
                  const r=d.getBoundingClientRect(), t=el?.getBoundingClientRect();
                  return [r.left+Math.min(50,r.width/2),innerHeight/2,t&&t.height?t.y+t.height/2-innerHeight/2:275]
                })("""
                    + json.dumps(target)
                    + ")"
                )
                check(pos, "NO_SCROLL_AREA")
                self.scroll(pos[0], pos[1], max(-380, min(380, pos[2])))
            raise LocalError("ADVANCED_CONTROL_NOT_FOUND")

        if not self.js(
            "!!document.querySelector("
            + json.dumps(selector)
            + ")?.getClientRects().length"
        ):
            reveal("ytcp-uploads-dialog #toggle-button")
            self.click("ytcp-uploads-dialog #toggle-button")
        reveal(selector)

        def chips():
            return self.js(
                """[...document.querySelectorAll('ytcp-uploads-dialog #tags-container ytcp-chip')].map(e=>(e.querySelector('#chip-text,.chip-text')||e).innerText.normalize('NFC').trim())"""
            )

        pending = self.js("document.querySelector(" + json.dumps(selector) + ").value")
        if chips() == tags and not pending:
            return
        self.click(selector)
        check(
            self.js(
                "document.activeElement===document.querySelector("
                + json.dumps(selector)
                + ")"
            ),
            "TAG_FOCUS",
        )
        with Editor(self, selector) as editor:
            if self.js("document.querySelector(" + json.dumps(selector) + ").value"):
                editor.type_text("")
            for _ in range(len(chips()) * 2):
                if not chips():
                    break
                editor.special("Backspace", "Backspace", 8)
                time.sleep(0.09)
            check(not chips(), "OLD_TAGS")
            for i, tag in enumerate(tags):
                editor.type_text(tag, False, True)
                until(lambda i=i: chips() == tags[: i + 1], "TAG_MISMATCH", 3)

    def progress(self):
        self.guard()
        return self.js(r"""(()=>{
        const d=document.querySelector('ytcp-uploads-dialog');
        if(!d)return null;
        const text=d.innerText.normalize('NFC');
        const ids=[...new Set([...d.querySelectorAll('a[href]')].map(a=>a.href.match(/(?:youtu\.be\/|\/video\/|\/shorts\/|watch\?v=)([\w-]{11})/)?.[1]).filter(Boolean))];
        return {id:ids.length===1?ids[0]:null,
        saved:/Saved as private|Đã lưu ở chế độ riêng tư|Saved as draft|Đã lưu dưới dạng bản nháp|Đã lưu làm bản nháp/i.test(text)&&!/Đang lưu|Saving/i.test(text),
        clear:/No issues found|Không phát hiện thấy vấn đề|Không tìm thấy vấn đề|Không phát hiện vấn đề/i.test(text)&&!/Đang tải lên|Đang xử lý|Uploading|Processing|Đang kiểm tra|Không thể tải/i.test(text),
        fields:['title','description'].map(k=>d.querySelector('#'+k+'-textarea #textbox')?.innerText.normalize('NFC').trim())}
        })()""")
