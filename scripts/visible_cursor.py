"""Click-through Win32 pointer. Batch and standalone modes, no page injection."""

import ctypes
from contextlib import contextmanager
import win32api as api
import win32con as c
import win32gui as g


@contextmanager
def physical_pixels():
    dpi = ctypes.windll.user32.SetThreadDpiAwarenessContext
    dpi.argtypes = (ctypes.c_void_p,)
    dpi.restype = ctypes.c_void_p
    previous = dpi(-4)  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
    if not previous:
        raise RuntimeError("POINTER_DPI_UNAVAILABLE")
    try:
        yield
    finally:
        dpi(previous)


def viewport(ui):
    """Locate Chromium's render surface, including toolbars, zoom and monitor DPI."""
    h = ui.w["hwnd"]
    width, height, dpr, zoom = ui.js(
        "[innerWidth,innerHeight,devicePixelRatio,visualViewport?.scale||1]"
    )
    if zoom != 1:
        raise RuntimeError("POINTER_PINCH_ZOOM")
    found = set()

    def child(hwnd, _):
        if (
            g.IsWindowVisible(hwnd)
            and g.GetClassName(hwnd) == "Chrome_RenderWidgetHostHWND"
        ):
            _, _, w, ht = g.GetClientRect(hwnd)
            if abs(w - width * dpr) <= 3 and abs(ht - height * dpr) <= 3:
                found.add((*g.ClientToScreen(hwnd, (0, 0)), dpr, w, ht))

    g.EnumChildWindows(h, child, None)
    if len(found) != 1:
        raise RuntimeError("POINTER_VIEWPORT_UNVERIFIED")
    return found.pop()


class Cursor:
    """Opaque arrow with a transparent surround and high-contrast click ring."""

    def __init__(self, owner, mapping):
        self.owner = owner
        self.mapping = mapping
        self.hwnd = 0

    def __enter__(self):
        flags = (
            c.WS_EX_LAYERED
            | c.WS_EX_TOOLWINDOW
            | c.WS_EX_TRANSPARENT
            | c.WS_EX_NOACTIVATE
        )
        self.hwnd = g.CreateWindowEx(
            flags, "STATIC", "", c.WS_POPUP, 0, 0, 80, 80, 0, 0, 0, None
        )
        try:
            # Exclude the hotspot itself even from WindowFromPoint, regardless
            # of cross-thread HTTRANSPARENT handling in the native file chooser.
            gdi = ctypes.windll.gdi32
            user = ctypes.windll.user32
            handle = ctypes.c_void_p
            gdi.CreateRectRgn.restype = handle
            gdi.CombineRgn.argtypes = (handle, handle, handle, ctypes.c_int)
            gdi.DeleteObject.argtypes = (handle,)
            user.SetWindowRgn.argtypes = (handle, handle, ctypes.c_int)
            region = gdi.CreateRectRgn(0, 0, 80, 80)
            hole = gdi.CreateRectRgn(37, 37, 44, 44)
            try:
                if (
                    not region
                    or not hole
                    or not gdi.CombineRgn(region, region, hole, 4)
                ):
                    raise RuntimeError("POINTER_REGION_UNAVAILABLE")
                if not user.SetWindowRgn(self.hwnd, region, False):
                    raise RuntimeError("POINTER_REGION_UNAVAILABLE")
                region = None  # Win32 now owns this region.
            finally:
                if region:
                    gdi.DeleteObject(region)
                if hole:
                    gdi.DeleteObject(hole)
            g.SetLayeredWindowAttributes(
                self.hwnd, api.RGB(255, 0, 255), 255, c.LWA_COLORKEY
            )
        except BaseException:
            g.DestroyWindow(self.hwnd)
            raise
        self.pressed = None
        return self

    def __exit__(self, *args):
        g.DestroyWindow(self.hwnd)

    def paint(self, pressed):
        dc = g.GetDC(self.hwnd)
        try:
            bg = g.CreateSolidBrush(api.RGB(255, 0, 255))
            try:
                g.FillRect(dc, (0, 0, 80, 80), bg)
            finally:
                g.DeleteObject(bg)

            def shape(fn, outline, width, fill=None):
                pen = g.CreatePen(c.PS_SOLID, width, api.RGB(*outline))
                brush = (
                    g.CreateSolidBrush(api.RGB(*fill))
                    if fill
                    else g.GetStockObject(c.NULL_BRUSH)
                )
                p0 = g.SelectObject(dc, pen)
                b0 = g.SelectObject(dc, brush)
                try:
                    fn()
                finally:
                    g.SelectObject(dc, b0)
                    g.SelectObject(dc, p0)
                    if fill:
                        g.DeleteObject(brush)
                    g.DeleteObject(pen)

            ink = (10, 29, 51)
            light = (255, 255, 255)
            accent = (255, 126, 15) if pressed else (0, 220, 245)
            r = 31 if pressed else 18

            def ring():
                g.Ellipse(dc, 40 - r, 40 - r, 41 + r, 41 + r)

            shape(ring, ink, 7 if pressed else 5)
            shape(ring, accent, 5 if pressed else 3)

            def arrow():
                g.Polygon(
                    dc,
                    [
                        (40, 40),
                        (43, 67),
                        (50, 60),
                        (56, 73),
                        (63, 69),
                        (56, 57),
                        (67, 56),
                        (40, 40),
                    ],
                )

            shape(arrow, light, 6, light)
            shape(arrow, ink, 3, accent)
        finally:
            g.ReleaseDC(self.hwnd, dc)

    def show(self, x, y, pressed=False):
        # Process paint and activation messages even during long movements.
        g.PumpWaitingMessages()
        if g.GetForegroundWindow() != self.owner:
            raise RuntimeError("POINTER_FOCUS_LOST")
        left, top, ratio, width, height = self.mapping
        px, py = round(x * ratio), round(y * ratio)
        if not (0 <= px < width and 0 <= py < height):
            raise RuntimeError("POINTER_OUT_OF_BOUNDS")
        self.center = left + px, top + py
        root = g.GetAncestor(self.owner, 3) or self.owner
        if g.GetWindow(self.hwnd, c.GW_OWNER) != root:
            g.SetWindowLong(self.hwnd, c.GWL_HWNDPARENT, root)
        if (
            g.GetWindow(self.hwnd, c.GW_OWNER) != root
            or g.GetWindowLong(self.hwnd, c.GWL_EXSTYLE) & c.WS_EX_TOPMOST
        ):
            raise RuntimeError("POINTER_OWNER_CHANGED")
        if g.GetForegroundWindow() != self.owner:
            raise RuntimeError("POINTER_FOCUS_LOST")
        g.SetWindowPos(
            self.hwnd,
            c.HWND_TOP,
            self.center[0] - 40,
            self.center[1] - 40,
            80,
            80,
            c.SWP_NOACTIVATE | c.SWP_SHOWWINDOW | c.SWP_NOSENDCHANGING,
        )
        if self.pressed != pressed:
            g.UpdateWindow(self.hwnd)
            self.paint(pressed)
            self.pressed = pressed
        g.PumpWaitingMessages()
        if not g.IsWindowVisible(self.hwnd):
            raise RuntimeError("POINTER_NOT_VISIBLE")

    def check_target(self, ui):
        if ui.pointer_mapping() != self.mapping:
            raise RuntimeError("POINTER_WINDOW_MOVED")
        h = g.WindowFromPoint(self.center)
        if h != self.owner and (not h or not g.IsChild(self.owner, h)):
            raise RuntimeError(
                f"POINTER_TARGET_COVERED {g.GetClassName(h) if h else None} overlay={h == self.hwnd}"
            )


# One topmost click-through window for an entire batch, including waiting for Studio.
from contextvars import ContextVar
from threading import Thread, Event
from queue import Queue, Empty
from contextlib import nullcontext

_active_pointer = ContextVar("active_pointer", default=None)
_Surface = Cursor


class BatchPointer:
    def __init__(self):
        self.mailbox = Queue()
        self.ready = Event()
        self.error = None
        self.hwnd = 0
        self.center = None
        self.samples = 0
        self.moves = 0
        self.thread = Thread(target=self.run, daemon=True)

    def run(self):
        try:
            with physical_pixels(), _Surface(0, None) as window:
                self.hwnd = window.hwnd
                self.ready.set()
                while True:
                    g.PumpWaitingMessages()
                    if self.center:
                        if not g.IsWindowVisible(self.hwnd):
                            raise RuntimeError("CONTINUOUS_POINTER_LOST")
                        self.samples += 1
                    try:
                        request = self.mailbox.get(timeout=0.03)
                    except Empty:
                        continue
                    if request is None:
                        return
                    owner, mapping, position, done, errors = request
                    try:
                        window.owner, window.mapping = owner, mapping
                        window.show(*position)
                        self.center = window.center
                        self.moves += 1
                    except BaseException as exc:
                        errors.append(exc)
                    finally:
                        done.set()
        except BaseException as exc:
            self.error = exc
            self.ready.set()

    def check(self):
        if self.error:
            raise self.error
        if not self.hwnd or not self.thread.is_alive():
            raise RuntimeError("CONTINUOUS_POINTER_NOT_READY")

    def present(self, owner, mapping, x, y, pressed=False):
        self.check()
        done, errors = Event(), []
        self.mailbox.put((owner, mapping, (x, y, pressed), done, errors))
        if not done.wait(3):
            raise RuntimeError("CONTINUOUS_POINTER_TIMEOUT")
        if errors:
            raise errors[0]
        self.check()

    def __enter__(self):
        self.thread.start()
        self.ready.wait(3)
        self.check()
        self.token = _active_pointer.set(self)
        # Only a verified browser viewport may place the pointer for the first time.
        return self

    def __exit__(self, *args):
        _active_pointer.reset(self.token)
        self.mailbox.put(None)
        self.thread.join(3)


def bind_to_ui(ui):
    active = _active_pointer.get()
    if active:
        ui.guard()
        with physical_pixels():
            mapping = viewport(ui)
            left, top, scale, w, h = mapping
            center = active.center
            if center and left <= center[0] < left + w and top <= center[1] < top + h:
                x, y = (center[0] - left) / scale, (center[1] - top) / scale
            else:
                x, y = w * 0.48 / scale, h * 0.46 / scale
            active.present(ui.w["hwnd"], mapping, x, y)


def continuous_pointer():
    cur = _active_pointer.get()
    return nullcontext(cur) if cur else BatchPointer()


class Cursor(_Surface):
    def __enter__(self):
        self.controller = _active_pointer.get()
        if not self.controller:
            return super().__enter__()
        self.controller.check()
        self.hwnd = self.controller.hwnd
        self.center = self.controller.center
        return self

    def release(self):
        # The selected button may just have opened or closed the native file dialog.
        x, y = self.center
        owner = g.GetForegroundWindow()
        root = g.GetWindow(self.hwnd, c.GW_OWNER)
        if root and (root == owner or g.GetAncestor(owner, 3) == root):
            self.controller.present(owner, (x, y, 1, 1, 1), 0, 0)

    def start_point(self):
        if not self.controller or self.center is None:
            return None
        left, top, ratio, width, height = self.mapping
        return (
            max(0, min(width - 1, self.center[0] - left)) / ratio,
            max(0, min(height - 1, self.center[1] - top)) / ratio,
        )

    def show(self, x, y, pressed=False):
        if not self.controller:
            return super().show(x, y, pressed)
        self.controller.present(self.owner, self.mapping, x, y, pressed)
        self.center = self.controller.center

    def __exit__(self, *args):
        if not self.controller:
            return super().__exit__(*args)
        self.controller.check()
