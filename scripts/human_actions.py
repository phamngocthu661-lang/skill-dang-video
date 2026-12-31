"""Shared pointer, editor and Windows file chooser actions."""

import ctypes, json, math, random, time, unicodedata


class LocalError(RuntimeError):
    pass


def check(ok, reason):
    if not ok:
        raise LocalError(reason)


def until(fn, reason, seconds=15):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        result = fn()
        if result:
            return result
        time.sleep(0.2)
    raise LocalError(reason)


def canonical(value):
    return unicodedata.normalize("NFC", normalize_lines(value))


def key_event(ui, down, up):
    ui.call("Input.dispatchKeyEvent", down)
    try:
        time.sleep(random.uniform(0.025, 0.057))
    finally:
        ui.call("Input.dispatchKeyEvent", up)


# Return the editor itself, not its contents (which may include credentials).
ACTIVE_EDITOR = """(() => {
    let el = document.activeElement;
    while (el) {
        if (el.shadowRoot?.activeElement) el = el.shadowRoot.activeElement;
        else if (el.tagName === 'IFRAME') el = el.contentDocument?.activeElement;
        else break;
    }
    if (!el || el.matches(':disabled, [aria-disabled="true"], [aria-readonly="true"]') || el.readOnly)
        return null;
    if (el.isContentEditable || el.tagName === 'TEXTAREA') return el;
    if (el.tagName === 'INPUT' &&
        /^(text|search|email|url|tel|number|date|time|datetime-local|month|week)$/.test(el.type))
        return el;
    return null;
})()"""


def normalize_lines(text):
    return str(text or "").replace("\r\n", "\n").replace("\r", "\n")


def character_events(character):
    if len(character) != 1:
        raise ValueError("Expected a single character")
    if character in ("\n", "\r"):
        data = {"key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13}
        character = "\r"
    else:
        data = {"key": character}
    return dict(data, type="keyDown", text=character), dict(data, type="keyUp")


class KeyboardError(RuntimeError):
    """An editor changed or a key was not acknowledged."""


class Editor:
    """Pin the specific editor node until entry completes."""

    def __init__(self, ui, selector=None):
        self.ui = ui
        ui.guard()
        expr = ACTIVE_EDITOR
        if selector:
            expr = (
                "(e=>e===document.querySelector("
                + json.dumps(selector)
                + ")?e:null)("
                + expr
                + ")"
            )
        self.editor = ui.call("Runtime.evaluate", {"expression": expr})["result"].get(
            "objectId"
        )
        if not self.editor:
            raise KeyboardError("WRONG_EDITOR")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.ui.call("Runtime.releaseObject", dict(objectId=self.editor))

    def check_focus(self):
        self.ui.guard()
        result = self.ui.call(
            "Runtime.callFunctionOn",
            dict(
                objectId=self.editor,
                functionDeclaration="function(){return this.isConnected && this === "
                + ACTIVE_EDITOR
                + "}",
                returnByValue=True,
            ),
        )
        if result.get("result", {}).get("value") is not True:
            raise KeyboardError("EDITOR_FOCUS_CHANGED")

    def press(self, down, up):
        self.check_focus()
        key_event(self.ui, down, up)

    def special(self, key, code, vk, modifiers=0):
        data = dict(key=key, code=code, windowsVirtualKeyCode=vk)
        self.press(
            dict(data, type="keyDown", modifiers=modifiers),
            dict(data, type="keyUp", modifiers=0),
        )

    def _require_selection(self, empty=False):
        # Check Ctrl+A was accepted before Backspace, also for contenteditable.
        result = self.ui.call(
            "Runtime.callFunctionOn",
            dict(
                objectId=self.editor,
                returnByValue=True,
                arguments=[{"value": empty}],
                functionDeclaration=r"""function(empty){
                if(!this.isContentEditable){
                    if(!this.value)return true;
                    return !empty&&this.selectionStart===0&&this.selectionEnd===this.value.length
                }
                if(!this.textContent)return true;
                if(empty)return false;
                const s=this.ownerDocument.getSelection();
                if(!s||!s.rangeCount||!this.contains(s.anchorNode)||!this.contains(s.focusNode))return false;
                return s.getRangeAt(0).toString()===this.textContent
            }""",
            ),
        )
        if result.get("result", {}).get("value") is not True:
            raise KeyboardError(
                "EDITOR_NOT_CLEARED" if empty else "EDITOR_NOT_SELECTED"
            )

    def type_text(self, text, clear_existing=True, press_enter=False):
        if clear_existing:
            self.special("a", "KeyA", 65, 2)
            time.sleep(random.uniform(0.055, 0.112))
            self.check_focus()
            self._require_selection()
            self.special("Backspace", "Backspace", 8)
            self.check_focus()
            self._require_selection(empty=True)
            time.sleep(random.uniform(0.06, 0.13))
        for char in canonical(text):
            self.press(*character_events(char))
            time.sleep(random.uniform(0.039, 0.094))
        if press_enter:
            self.special("Enter", "Enter", 13)


def gesture(fn):
    """Nested hover/move/scroll operations share the same on-screen cursor."""
    from functools import wraps

    @wraps(fn)
    def visible(self, *args, **kwargs):
        hwnd = getattr(self, "w", {}).get("hwnd")
        if not hwnd and getattr(self, "row", {}).get("profile_dir"):
            raise LocalError("POINTER_WINDOW_REQUIRED")
        if self._cursor is not None or not hwnd:
            return fn(self, *args, **kwargs)
        from visible_cursor import Cursor, physical_pixels

        with physical_pixels():
            self.guard()
            with Cursor(hwnd, self.pointer_mapping()) as cursor:
                self._cursor = cursor
                self._pointer = cursor.start_point() or self._pointer
                try:
                    return fn(self, *args, **kwargs)
                finally:
                    self._cursor = None

    return visible


class HumanActions:
    """One virtual pointer per attached page, in viewport CSS pixels."""

    _pointer = None
    _cursor = None

    def pointer_mapping(self):
        from visible_cursor import viewport

        return viewport(self)

    def _show(self, x, y, pressed=False):
        if self._cursor:
            self._cursor.show(x, y, pressed)
            if pressed:
                self._cursor.check_target(self)

    def _mouse(self, kind, x, y, **args):
        self.call("Input.dispatchMouseEvent", dict(type=kind, x=x, y=y, **args))

    @gesture
    def move_to(self, x, y):
        width, height = self.guard()
        check(0 <= x < width and 0 <= y < height, "POINTER_OUTSIDE_VIEWPORT")
        x0, y0 = self._pointer or (width * 0.48, height * 0.46)
        x0, y0 = min(x0, width - 1), min(y0, height - 1)
        dx, dy = x - x0, y - y0
        distance = math.hypot(dx, dy)
        count = min(98, max(32, math.ceil(distance / 10))) if self._cursor else 14
        bend = random.uniform(-0.16, 0.16)
        duration = 0.65 + min(1.12, distance / 760) if self._cursor else 0.28
        if self._cursor:
            self._show(x0, y0)
            time.sleep(0.18)
        started = time.monotonic()
        for n in range(1, count + 1):
            self.guard()
            u = n / count
            t = u * u * (3 - 2 * u)
            offset = 2 * t * (1 - t) * bend
            px = max(0, min(width - 1, x0 + dx * t - dy * offset))
            py = max(0, min(height - 1, y0 + dy * t + dx * offset))
            if n == count:
                px, py = x, y
            self._show(px, py)
            self._mouse("mouseMoved", px, py)
            self._pointer = (px, py)
            time.sleep(
                max(
                    0.008 if self._cursor else 0,
                    started + duration * u - time.monotonic(),
                )
            )
        return x, y

    def _target(self, selector, offset):
        return self.js(
            r"""(([s,ox,oy])=>{
          const nodes=[...document.querySelectorAll(s)].filter(n=>n.getClientRects().length&&!n.closest('[disabled],[aria-disabled=true]'));
          if(nodes.length!==1)return null;
          const e=nodes[0],r=e.getBoundingClientRect();
          const x=r.left+r.width/2+ox*Math.min(r.width,90),y=r.top+r.height/2+oy*Math.min(r.height,52);
          const hit=document.elementFromPoint(x,y);
          return hit&&e.contains(hit)?[x,y]:null
        })("""
            + json.dumps([selector, *offset])
            + ")"
        )

    def locate(self, selector):
        return self._target(selector, (0, 0))

    @gesture
    def hover(self, selector):
        self.guard()
        center = until(
            lambda: self.locate(selector), "CONTROL_UNAVAILABLE " + selector, 10
        )
        offset = (random.uniform(-0.13, 0.13), random.uniform(-0.12, 0.12))
        dest = self._target(selector, offset)
        if not dest:
            dest, offset = center, (0, 0)
        # Chromium may shift layout while a dropdown closes. Never click a stale point.
        for attempt in range(3):
            self.move_to(*dest)
            time.sleep(0.48 if self._cursor else 0.16)
            self.guard()
            current = self._target(selector, offset)
            if current == dest:
                return dest
            if not self._cursor or current is None:
                break
            dest = current
        raise LocalError("CONTROL_MOVED")

    @gesture
    def click(self, selector):
        x, y = self.hover(selector)
        self._show(x, y, True)
        self._mouse("mousePressed", x, y, button="left", buttons=1, clickCount=1)
        try:
            time.sleep(0.13 if self._cursor else 0.08)
        finally:
            self._mouse("mouseReleased", x, y, button="left", buttons=0, clickCount=1)
            if self._cursor and self._cursor.controller:
                self._cursor.release()
        time.sleep(0.56 if self._cursor else 0.4)

    def scroll_point(self, x, y, delta):
        """Keep the current pointer if the same container receives the wheel."""
        if not self._cursor or self._pointer is None:
            return x, y
        px, py = self._pointer
        decision = self.js(
            """(([x,y,px,py,delta])=>{
          function owner(x,y){
            let e=document.elementFromPoint(x,y);
            while(e&&e!==document.documentElement){
              if(/^(auto|scroll|overlay)$/.test(getComputedStyle(e).overflowY) &&
                 e.scrollHeight>e.clientHeight+2)return e;
              e=e.parentElement;
            }
            return e?document.scrollingElement:null;
          }
          const region=owner(x,y);
          if(!region)return [x,y];
          if(region===owner(px,py))return [px,py];
          let box=region.getBoundingClientRect();
          let l=Math.max(0,box.left)+12,r=Math.min(innerWidth,box.right)-22;
          let t=Math.max(0,box.top)+14,b=Math.min(innerHeight,box.bottom)-14;
          if(r<l||b<t)return [x,y];
          let nx=Math.max(l,Math.min(r,px)), ny=Math.max(t,Math.min(b,py));
          for(const [cx,cy] of [[nx,ny],[nx,y],[x,ny],[x,y]]){
            if(owner(cx,cy)===region)return [cx,cy];
          }
          return [x,y];
        })("""
            + json.dumps([x, y, px, py, delta])
            + ")"
        )
        check(
            isinstance(decision, list) and len(decision) == 2, "INVALID_SCROLL_REGION"
        )
        return tuple(decision)

    @gesture
    def scroll(self, x, y, delta):
        check(abs(delta) >= 0.5, "SCROLL_NO_PROGRESS")
        self.guard()
        x, y = self.scroll_point(x, y, delta)
        if self._cursor and self._pointer == (x, y):
            self._show(x, y)
        else:
            self.move_to(x, y)
        if self._cursor:
            self._cursor.check_target(self)
        count = max(1, math.ceil(abs(delta) / random.uniform(65, 100)))
        weights = [
            random.uniform(0.86, 1.14) * math.sin(math.pi * (i + 0.5) / count)
            for i in range(count)
        ]
        total = sum(weights)
        for weight in weights:
            self.guard()
            self._mouse("mouseWheel", x, y, deltaX=0, deltaY=delta * weight / total)
            time.sleep(0.09 if self._cursor else 0.05)
        time.sleep(0.37 if self._cursor else 0.15)

    def escape(self):
        self.guard()
        data = dict(key="Escape", code="Escape", windowsVirtualKeyCode=27)
        key_event(self, dict(data, type="keyDown"), dict(data, type="keyUp"))
        time.sleep(random.uniform(0.37, 0.63))

    def write(self, selector, value):
        with Editor(self, selector) as editor:
            editor.type_text(value)


def utf16_units(char):
    raw = char.encode("utf-16-le")
    return [int.from_bytes(raw[i : i + 2], "little") for i in range(0, len(raw), 2)]


def chrome_picker_process(pid, browser_pid):
    if pid == browser_pid:
        return True
    import psutil

    try:
        child = psutil.Process(pid)
        browser = psutil.Process(browser_pid)
        return (
            child.name().lower() == browser.name().lower()
            and child.exe() == browser.exe()
            and browser in child.parents()
        )
    except psutil.Error:
        return False


def native_file(w, path, before_submit):
    """Accept only the focused filename editor owned by this Chrome window."""
    from ctypes import wintypes as wt

    import win32api
    import win32gui as gui
    import win32process as proc

    user = ctypes.windll.user32

    class Info(ctypes.Structure):
        _fields_ = [
            ("size", wt.DWORD),
            ("flags", wt.DWORD),
            *(
                (k, wt.HWND)
                for k in ("active", "focus", "capture", "menu", "move", "caret")
            ),
            ("rect", wt.RECT),
        ]

    class Key(ctypes.Structure):
        _fields_ = [
            ("vk", wt.WORD),
            ("scan", wt.WORD),
            ("flags", wt.DWORD),
            ("time", wt.DWORD),
            ("extra", ctypes.c_size_t),
        ]

    class Payload(ctypes.Union):
        _fields_ = [
            ("key", Key),
            (
                "padding",
                ctypes.c_byte * (32 if ctypes.sizeof(ctypes.c_void_p) == 8 else 24),
            ),
        ]

    class Input(ctypes.Structure):
        _fields_ = [("kind", wt.DWORD), ("payload", Payload)]

    from functools import lru_cache

    trusted = lru_cache(maxsize=1)(chrome_picker_process)

    def dialog():
        h = gui.GetForegroundWindow()
        return (
            h
            if h
            and gui.GetClassName(h) == "#32770"
            and gui.GetWindow(h, 4) == w["hwnd"]
            and trusted(proc.GetWindowThreadProcessId(h)[1], w["pid"])
            and gui.GetWindowText(h) in ("Open", "Mở")
            else None
        )

    h = until(dialog, "FILE_DIALOG_NOT_OWNED", 12)

    def focus():
        info = Info()
        info.size = ctypes.sizeof(info)
        check(
            dialog() == h
            and user.GetGUIThreadInfo(
                proc.GetWindowThreadProcessId(h)[0], ctypes.byref(info)
            )
            and info.focus
            and gui.IsChild(h, info.focus)
            and gui.GetClassName(info.focus) == "Edit",
            "FILE_FOCUS_LOST",
        )
        parent = gui.GetParent(info.focus)
        check(
            gui.GetDlgCtrlID(info.focus) == 1148
            or (
                gui.GetClassName(parent) == "ComboBox"
                and (
                    gui.GetDlgCtrlID(parent) == 1148
                    or gui.GetDlgCtrlID(gui.GetParent(parent)) == 1148
                )
            ),
            "NOT_FILENAME_FIELD",
        )
        return info.focus

    # Wait until the native dialog has painted and accepted focus.
    time.sleep(0.75)
    edit = focus()
    time.sleep(0.35)
    check(focus() == edit, "FILE_FOCUS_LOST")

    def value():
        buf = ctypes.create_unicode_buffer(4096)
        user.SendMessageW(wt.HWND(edit), 13, len(buf), buf)
        return buf.value

    def pair(vk, scan, flags):
        check(
            focus() == edit
            and not any(user.GetAsyncKeyState(k) & 32768 for k in (16, 17, 18, 91, 92)),
            "FILE_FOCUS_LOST",
        )
        units = scan if isinstance(scan, list) else [scan]
        # A surrogate pair must be submitted together.
        events = [
            Input(1, Payload(key=Key(vk, unit, flags | up, 0, 0)))
            for unit in units
            for up in (0, 2)
        ]
        inputs = (Input * len(events))(*events)
        check(
            user.SendInput(len(events), inputs, ctypes.sizeof(Input)) == len(events),
            "KEY_FAILED",
        )
        gui.PumpWaitingMessages()
        time.sleep(0.122 if vk == 0 else 0.21)

    def clear_filename():
        if not value():
            return
        # Select all only in the verified filename box, in one atomic input batch.
        check(
            focus() == edit
            and not any(user.GetAsyncKeyState(k) & 32768 for k in (16, 17, 18, 91, 92)),
            "FILE_FOCUS_LOST",
        )
        chord = (Input * 4)(
            *(
                Input(1, Payload(key=Key(vk, 0, up, 0, 0)))
                for vk, up in [(17, 0), (65, 0), (65, 2), (17, 2)]
            )
        )
        sent = user.SendInput(len(chord), chord, ctypes.sizeof(Input))
        if 0 < sent < len(chord):
            release = (Input * 2)(chord[2], chord[3])
            user.SendInput(2, release, ctypes.sizeof(Input))
        check(sent == len(chord), "KEY_FAILED")
        time.sleep(random.uniform(0.065, 0.115))
        check(focus() == edit, "FILE_FOCUS_LOST")
        a, b = wt.DWORD(), wt.DWORD()
        user.SendMessageW(wt.HWND(edit), 0x00B0, ctypes.byref(a), ctypes.byref(b))
        check(
            a.value == 0 and b.value == len(value().encode("utf-16-le")) // 2,
            "FILENAME_NOT_SELECTED",
        )
        pair(8, 0, 0)
        check(not value(), "FILENAME_NOT_EMPTY")

    def matches(expected):
        check(focus() == edit, "FILE_FOCUS_LOST")
        actual = value()
        if actual == expected:
            return True
        # Explorer may display a highlighted suggestion after the caret.
        a, b = wt.DWORD(), wt.DWORD()
        user.SendMessageW(wt.HWND(edit), 0x00B0, ctypes.byref(a), ctypes.byref(b))
        return (
            actual.startswith(expected)
            and a.value == len(expected.encode("utf-16-le")) // 2
            and b.value == len(actual.encode("utf-16-le")) // 2
        )

    from visible_cursor import Cursor, physical_pixels

    with physical_pixels():
        left, top, right, bottom = gui.GetWindowRect(h)
        x0, y0, x1, y1 = gui.GetWindowRect(edit)
        with Cursor(h, (left, top, 1, right - left, bottom - top)) as cursor:
            cursor.show(max(1, x0 - left + 30), max(1, y0 - top - 25))
            for attempt in range(2):
                clear_filename()
                time.sleep(0.45)
                expected = ""
                for char in str(path):
                    pair(0, utf16_units(char), 4)
                    expected += char
                    if not matches(expected):
                        time.sleep(0.35)
                        if not matches(expected):
                            break
                    if char in (":", chr(92)):
                        time.sleep(0.15)
                time.sleep(0.42)
                check(focus() == edit, "FILE_FOCUS_LOST")
                if value() == str(path):
                    break
                if attempt:
                    raise LocalError("PATH_READBACK_FAILED at " + str(len(expected)))
                # One correction in the same focused edit, before any submission.
                time.sleep(0.85)
    check(focus() == edit and value() == str(path), "PATH_READBACK_FAILED")
    check(
        chrome_picker_process(proc.GetWindowThreadProcessId(h)[1], w["pid"]),
        "FILE_DIALOG_NOT_OWNED",
    )
    # Commit the edit and dismiss shell auto-complete before targeting Open.
    check(dialog() == h and focus() == edit and value() == str(path), "PATH_CHANGED")
    pair(9, 0, 0)
    time.sleep(0.48)
    check(dialog() == h and value() == str(path), "PATH_CHANGED_AFTER_TAB")

    # Use the same visible trajectory as the Studio controls, including Open.
    class FileButton(HumanActions):
        def __init__(self):
            self.w = {"hwnd": h}
            self.button = gui.GetDlgItem(h, 1)  # IDOK
            left, top, right, bottom = gui.GetWindowRect(h)
            mx, my = win32api.GetCursorPos()
            self._pointer = (
                min(max(1, mx - left), right - left - 2),
                min(max(1, my - top), bottom - top - 2),
            )
            check(
                self.button and gui.GetClassName(self.button) == "Button",
                "OPEN_BUTTON_MISSING",
            )

        def pointer_mapping(self):
            left, top, right, bottom = gui.GetWindowRect(h)
            return left, top, 1, right - left, bottom - top

        def guard(self):
            check(
                dialog() == h
                and gui.IsWindow(edit)
                and gui.IsChild(h, edit)
                and value() == str(path),
                "PATH_CHANGED",
            )
            check(
                gui.IsChild(h, self.button)
                and gui.IsWindowVisible(self.button)
                and gui.IsWindowEnabled(self.button)
                and gui.GetWindowText(self.button).replace("&", "").strip()
                in ("Open", "Mở"),
                "OPEN_BUTTON_UNVERIFIED",
            )
            return self.pointer_mapping()[-2:]

        def _target(self, selector, offset):
            self.guard()
            x, y, w, ht = gui.GetWindowRect(self.button)
            px, py = (x + w) // 2, (y + ht) // 2
            check(gui.WindowFromPoint((px, py)) == self.button, "OPEN_BUTTON_COVERED")
            left, top, *_ = self.pointer_mapping()
            return [px - left, py - top]

        def _mouse(self, kind, x, y, **args):
            left, top, *_ = self._cursor.mapping
            point = (round(left + x), round(top + y))
            # Windows common dialogs also consult the physical pointer and capture.
            # Move on the very same path. Never send button events to another HWND.
            if kind == "mouseMoved":
                check(
                    not any(
                        user.GetAsyncKeyState(k) & 32768
                        for k in (1, 2, 4, 16, 17, 18, 91, 92)
                    ),
                    "POINTER_BUSY",
                )
                check(user.SetCursorPos(*point), "POINTER_MOVE_FAILED")
                gui.PumpWaitingMessages()
                return
            if kind == "mousePressed":
                self.guard()
                check(
                    self.locate("Open") == [x, y] and win32api.GetCursorPos() == point,
                    "OPEN_BUTTON_MOVED",
                )
                before_submit()
                self.guard()
                check(
                    win32api.GetCursorPos() == point
                    and gui.WindowFromPoint(point) == self.button
                    and not any(
                        user.GetAsyncKeyState(k) & 32768
                        for k in (1, 2, 4, 16, 17, 18, 91, 92)
                    ),
                    "OPEN_BUTTON_CHANGED",
                )

                # Submit down and up atomically after the final hit test, so no
                # manual pointer motion can slip between the two events.
                class Mouse(ctypes.Structure):
                    _fields_ = [
                        ("dx", wt.LONG),
                        ("dy", wt.LONG),
                        ("data", wt.DWORD),
                        ("flags", wt.DWORD),
                        ("time", wt.DWORD),
                        ("extra", ctypes.c_size_t),
                    ]

                check(
                    ctypes.sizeof(Mouse) == ctypes.sizeof(Payload), "MOUSE_INPUT_LAYOUT"
                )
                events = (Input * 2)()
                for item, flag in zip(events, (2, 4)):
                    ctypes.cast(
                        ctypes.byref(item.payload), ctypes.POINTER(Mouse)
                    ).contents.flags = flag
                check(
                    dialog() == h
                    and value() == str(path)
                    and gui.WindowFromPoint(point) == self.button
                    and win32api.GetCursorPos() == point
                    and gui.IsWindowEnabled(self.button),
                    "OPEN_BUTTON_CHANGED",
                )
                # Keep the click ring visible before handing off to the OS.
                time.sleep(0.35)
                self.guard()
                # The transparent hotspot keeps the same cursor visible on Open.
                gui.PumpWaitingMessages()
                check(
                    dialog() == h
                    and win32api.GetCursorPos() == point
                    and gui.WindowFromPoint(point) == self.button
                    and value() == str(path)
                    and gui.IsWindowEnabled(self.button)
                    and not any(
                        user.GetAsyncKeyState(k) & 32768
                        for k in (1, 2, 4, 16, 17, 18, 91, 92)
                    ),
                    "OPEN_BUTTON_CHANGED",
                )
                count = user.SendInput(2, events, ctypes.sizeof(Input))
                if count == 1:
                    user.SendInput(1, ctypes.byref(events[1]), ctypes.sizeof(Input))
                check(count == 2, "OPEN_CLICK_FAILED")
                return
            check(kind == "mouseReleased", "OPEN_CLICK_EVENT")

            def finished():
                gui.PumpWaitingMessages()
                return not gui.IsWindow(h) or not gui.IsWindowVisible(h)

            until(finished, "OPEN_NOT_CONFIRMED", 7)

    FileButton().click("Open")


class KeyboardSession(Editor):
    """Legacy one-page WebSocket adapter. Reuse Editor for every input event."""

    def __init__(self, ws):
        self.ui = self
        self.ws = ws
        self.seq = 0
        self.editor = self.command("Runtime.evaluate", expression=ACTIVE_EDITOR)[
            "result"
        ].get("objectId")
        if not self.editor:
            raise KeyboardError("Chưa chọn ô nhập văn bản.")

    def command(self, method, **params):
        self.seq += 1
        self.ws.send(json.dumps({"id": self.seq, "method": method, "params": params}))
        while True:
            reply = json.loads(self.ws.recv())
            if reply.get("id") == self.seq:
                if "error" in reply or "result" not in reply:
                    raise KeyboardError("Trình duyệt không xác nhận thao tác bàn phím.")
                return reply["result"]

    def guard(self):
        result = self.command(
            "Runtime.evaluate", expression="document.hasFocus()", returnByValue=True
        )
        if result.get("result", {}).get("value") is not True:
            raise KeyboardError("EDITOR_FOCUS_CHANGED")

    def call(self, method, params):
        return self.command(method, **params)
