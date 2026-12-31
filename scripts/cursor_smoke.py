"""Visible local smoke test. Requires Playwright Chromium and Pillow. No account."""
import time
import json
import uuid
import ctypes
import win32gui as gui
import win32process as proc
from playwright.sync_api import sync_playwright
from PIL import ImageGrab
from human_actions import HumanActions


class Demo(HumanActions):
    def __init__(self, page, h):
        self.page=page
        self.cdp=page.context.new_cdp_session(page)
        self.w={"hwnd":h,"pid":proc.GetWindowThreadProcessId(h)[1]}
        self.seen=[]
        self.flash=False
        self.mapping=None

    def js(self, expr):
        return self.page.evaluate(expr)

    def call(self, method, params):
        return self.cdp.send(method,params)

    def guard(self):
        if gui.GetForegroundWindow()!=self.w["hwnd"] or not self.js(
            "location.href==='about:blank' && document.hasFocus()"):
            raise RuntimeError("DEMO_FOCUS_LOST")
        return self.js("[innerWidth,innerHeight]")

    def _mouse(self,kind,x,y,**kwargs):
        super()._mouse(kind,x,y,**kwargs)
        if kind=="mouseMoved" and len(self.seen)<4 and (not self.seen or abs(self._cursor.center[0]-self.seen[-1][0])>55):
            self.capture(False)
        if kind=="mousePressed":
            self.capture(True)

    def capture(self, pressed):
        x,y=self._cursor.center
        time.sleep(.045)
        pixels=ImageGrab.grab((x-36,y-36,x+36,y+36),include_layered_windows=True,all_screens=True)
        target=(255,126,15) if pressed else (0,220,245)
        count=sum(n for n,c in pixels.getcolors(72*72) if all(abs(a-b)<8 for a,b in zip(c,target)))
        if count<60:
            raise RuntimeError(f"POINTER_NOT_RENDERED {count} {pixels.getpixel((48,54))}")
        if pressed:
            self.flash=True
        else:
            self.seen.append([x,y])


def window(tag):
    hits=[]
    def find(h,_):
        if gui.IsWindowVisible(h) and gui.GetClassName(h)=="Chrome_WidgetWin_1" and tag in gui.GetWindowText(h):
            hits.append(h)
    gui.EnumWindows(find,None)
    if len(hits)!=1:
        raise RuntimeError("DEMO_WINDOW_NOT_FOUND")
    h=hits[0]
    if gui.GetForegroundWindow()!=h:
        user=ctypes.windll.user32
        f=user.GetWindowThreadProcessId(gui.GetForegroundWindow(),None)
        caller=ctypes.windll.kernel32.GetCurrentThreadId()
        attached=user.AttachThreadInput(caller,f,True)
        try:
            user.BringWindowToTop(h)
            user.SetForegroundWindow(h)
        finally:
            if attached:
                user.AttachThreadInput(caller,f,False)
    return h


def run(picker=False):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=False,args=["--window-size=1024,700"])
        try:
            page=browser.new_page(no_viewport=True,offline=True)
            tag="Cursor QA "+uuid.uuid4().hex[:8]
            page.set_content("""<!doctype html><meta charset=utf-8><title>"""+tag+"""</title>
<style>body{font:22px Segoe UI;background:#f1f5fa;color:#123853;margin:7vh 6vw}
h1{font-size:34px}button{position:absolute;bottom:15%;padding:22px 28px;font:bold 19px Segoe UI;
border:none;border-radius:14px;background:#dfe5ed;color:#25435b}#target{right:7%;background:#0d6159;color:white}
#target:active{background:#223654}#out{color:#10635d;font-weight:600}</style>
<h1>Kiểm thử con trỏ</h1><p>Trang cục bộ · Không kết nối YouTube</p>
<p id="out">Đang di chuyển tới nút bên phải…</p>
<button id="other">Nút đối chứng</button><button id="target">Xác nhận thử</button>
<script>let moves=0, hits=[], events=[];
document.addEventListener('mousemove',()=>moves++);
for (let ev of ['mousedown','mouseup','click']) document.addEventListener(ev,e=>{
events.push(ev); if(ev==='click'){hits.push(e.target.id);out.textContent=e.target.id==='target'?'Đã bấm đúng nút':'Sai nút'}})
</script>""")
            page.bring_to_front()
            time.sleep(.65)
            h=window(tag)
            time.sleep(.4)
            demo=Demo(page,h)
            demo._pointer=(90,180)
            demo.click("#target")
            result=page.evaluate("({moves,hits,events})")
            assert result["moves"]>=10 and result["hits"]==["target"]
            assert result["events"]==["mousedown","mouseup","click"]
            assert len(demo.seen)>=3 and demo.flash
            if picker:
                import tempfile
                from pathlib import Path
                from human_actions import native_file
                with tempfile.TemporaryDirectory() as directory:
                    sample=Path(directory)/"01_LAN_CUNG_TAM"/"04_tom_tit"/"video thử nhẹ 01.mp4"
                    sample.parent.mkdir(parents=True)
                    sample.write_bytes(b"local picker test")
                    page.set_content("<title>"+tag+"</title><input type=file style='position:fixed;bottom:20%;right:5%;width:140px;height:43px' id='pick'>")
                    verified=[]
                    demo.click("#pick")
                    native_file(demo.w,sample,lambda:verified.append(True))
                    page.wait_for_function("document.getElementById('pick').files.length===1",timeout=5000)
                    selected=page.evaluate("document.getElementById('pick').files[0].name")
                    if selected!=sample.name or verified!=[True]:
                        raise RuntimeError("PICKER_RESULT_MISMATCH")
                    result['picker_verified']=True
            print(json.dumps(dict(ok=True,**result,screen=demo.seen,click_ring=demo.flash)),flush=True)
            time.sleep(.9)
        finally:
            browser.close()


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--picker",action="store_true",help="Kiểm tra nút Mở trên tệp tạm")
    options=parser.parse_args()
    try:
        run(options.picker)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print(json.dumps({"ok":False,"error":str(exc)[:450] or type(exc).__name__}))
        raise SystemExit(1)
