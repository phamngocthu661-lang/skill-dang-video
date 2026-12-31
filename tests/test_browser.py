"""Local Chromium integration tests. No GPM, Studio or account required."""

import json
import os
from pathlib import Path
import sys
import unittest
import unicodedata
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import studio
import studio_controls
from human_actions import Editor, KeyboardError, LocalError, canonical

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

TEMPLATE = """<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kiểm tra chuột và bàn phím</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#eff4f7;color:#183649;font:16px/1.5 'Segoe UI',sans-serif}
#shell{margin:3vh auto;width:min(94%,900px)}#stage{position:relative;width:900px;height:580px;transform-origin:top left;background:white;overflow:hidden;border-radius:22px;padding:34px 44px;box-shadow:0 10px 35px #26475d10}
strong{font-size:13px;letter-spacing:2px;color:#006d5d}h1{font-size:29px;margin:7px 0 4px}p{margin:0 0 16px;color:#527081}
#box{height:282px;overflow-y:auto;padding:16px 24px;background:#f2f7f8;border:1px solid #d8e5e8;border-radius:13px}
label{display:block;margin:0 0 7px;font-weight:600}
.field{height:54px;background:white;white-space:pre-wrap;border:1px solid #acc1cd;padding:11px 16px;border-radius:8px;font-size:19px}
#desc{height:103px}.field.mark,.field:focus{outline:2px solid #13937e}#rows{height:120px;padding-top:26px;color:#53707e}
#submit,#again{background:#086655;border:0;border-radius:9px;color:white;padding:12px 23px;font:600 16px 'Segoe UI';cursor:pointer}
#submit{display:inline-block;margin:21px 0 45px 537px;white-space:nowrap}
#foot{display:flex;justify-content:space-between;align-items:center;margin-top:22px}
#stat{font-variant-numeric:tabular-nums;font-size:16px}#line{background:#dbeae9;height:5px;margin-top:23px;border-radius:4px}#bar{height:100%;width:0;background:#00967d}
#mouse{position:absolute;width:14px;height:14px;pointer-events:none;transform:translate(-50%,-50%);background:#d35019;box-shadow:0 0 0 6px #d3501920;border:2px solid white;border-radius:50%}
#mouse.down{box-shadow:0 0 0 14px #d3501940}#again{background:#e7f3f1;color:#086655}
</style>
<div id="shell"><div id="stage">
<strong>CHROMIUM · PHÁT LẠI SỰ KIỆN ĐÃ GHI</strong>
<h1>Chuột và bàn phím tiếng Việt</h1>
<p>Dữ liệu mẫu trên trang thử cục bộ. Chấm cam là vị trí con trỏ mà Chromium nhận được.</p>
<div id="box"><label>Tiêu đề</label><div class="field" id="title" contenteditable="true">Tiêu đề cũ</div>
<div id="rows">Cuộn xuống để xem mô tả và nút kiểm tra.</div>
<label>Mô tả</label><div class="field" id="desc" contenteditable="true">Nội dung cũ</div>
<button id="submit">Kiểm tra xong</button></div>
<div id="foot"><span id="stat">Chuẩn bị phát lại…</span><button id="again">Phát lại</button></div>
<div id="line"><div id="bar"></div></div><div id="mouse"></div></div></div>"""
RECORD = """<script>
window.trace=[];
const stage=document.getElementById('stage'), origin=performance.now();
function record(e){
 const r=stage.getBoundingClientRect(),t=e.target;
 trace.push([Math.round(performance.now()-origin),e.type,t.id||'',
 e.clientX===undefined?null:Math.round(e.clientX-r.x),e.clientY===undefined?null:Math.round(e.clientY-r.y),
 e.type==='input'?t.innerText:e.type==='scroll'?t.scrollTop:null,e.isTrusted]);
}
for(const name of ['mousemove','mousedown','mouseup','click','wheel','scroll','keydown','keyup','input','paste'])document.addEventListener(name,record,true)
</script></html>"""
PLAY = """<script>
const trace=TRACE_DATA, by=id=>document.getElementById(id), pointer=by('mouse'),box=by('box');
function fit(){const f=by('shell').clientWidth/900;by('stage').style.transform='scale('+f+')';by('shell').style.height=(580*f)+'px'}
addEventListener('resize',fit);fit();
let frame;
function play(){
 cancelAnimationFrame(frame);box.scrollTop=0;pointer.className='';pointer.hidden=true;
 by('title').textContent='Tiêu đề cũ';by('desc').textContent='Nội dung cũ';
 let idx=0,moves=0,wheels=0,keys=0,clicks=0,start=performance.now();
 function draw(now){
 const elapsed=now-start;
 while(idx<trace.length&&trace[idx][0]<=elapsed){
 const [,event,id,x,y,value]=trace[idx++];
 if(event==='mousemove'){moves++;pointer.hidden=false;pointer.style.left=x+'px';pointer.style.top=y+'px'}
 if(event==='mousedown')pointer.className='down';
 if(event==='mouseup')pointer.className='';
 if(event==='click'){clicks++;for(const f of ['title','desc'])by(f).classList.toggle('mark',f===id)}
 if(event==='wheel')wheels++;
 if(event==='scroll'&&id==='box')box.scrollTop=value;
 if(event==='keydown')keys++;
 if(event==='input'&&['title','desc'].includes(id))by(id).textContent=value;
 }
 by('bar').style.width=Math.min(100,100*elapsed/trace[trace.length-1][0])+'%';
 by('stat').textContent=(idx===trace.length?'Hoàn tất · ':'')+moves+' điểm di chuyển · '+clicks+' lần bấm · '+wheels+' nhịp cuộn · '+keys+' lần nhấn phím';
 if(idx<trace.length)frame=requestAnimationFrame(draw);
 }
 frame=requestAnimationFrame(draw)
}
by('again').addEventListener('click',play);play()
</script></html>"""


class BrowserBridge:
    def __init__(self, page):
        self.page = page
        self.cdp = page.context.new_cdp_session(page)

    def call(self, method, params, session):
        return self.cdp.send(method, params)

    def evaluate(self, session, expr):
        return self.page.evaluate(expr)


@unittest.skipUnless(sync_playwright, "Optional Playwright Chromium test")
class Chromium(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser = cls.pw.chromium.launch(headless=True)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 1000, "height": 740})
        self.addCleanup(self.page.close)
        self.page.set_content(TEMPLATE + RECORD)
        # Headless Chromium has no Win32 window. The CDP events and DOM focus checks are real.
        self.enterContext(patch.object(studio_controls, "require_foreground"))
        w = {"hwnd": 0, "url": self.page.evaluate("location.origin+location.pathname")}
        self.ui = studio_controls.DraftUI(BrowserBridge(self.page), None, w, {})

    def test_real_events(self):
        u = self.ui
        a = "Đắk Lắk mùa mưa"
        b = "Hồ nước xanh\nCà phê chín ☕"
        u.field("#title", unicodedata.normalize("NFD", a))
        x, y = self.page.evaluate(
            "()=>{let r=document.getElementById('box').getBoundingClientRect();return [r.x+r.width*.73,r.y+r.height*.52]}"
        )
        u.scroll(x, y, 255)
        u.field("#desc", b)
        u.click("#submit")
        trace = self.page.evaluate("trace")
        self.assertEqual(self.page.locator("#title").inner_text(), a)
        self.assertEqual(canonical(self.page.locator("#desc").inner_text()), b)
        events = [e[1] for e in trace]
        self.assertEqual(
            [e[2] for e in trace if e[1] == "click"], ["title", "desc", "submit"]
        )
        self.assertGreater(events.count("mousemove"), 14)
        self.assertGreater(events.count("wheel"), 1)
        self.assertNotIn("paste", events)
        self.assertEqual(events.count("keydown"), len(a) + len(b) + 4)
        self.assertEqual(events.count("keyup"), events.count("keydown"))
        self.assertTrue(all(e[6] for e in trace))
        self.assertGreaterEqual(events.count("input"), len(a) + len(b))
        self.assertGreater(
            len(
                set(e[0] - p[0] for e, p in zip(trace[1:], trace) if e[1] == "keydown")
            ),
            2,
        )
        if os.environ.get("VIDEO_RECORD_DEMO") == "1":
            sample = json.dumps(
                trace, ensure_ascii=False, separators=(",", ":")
            ).replace("<", r"\u003c")
            html = TEMPLATE.replace('contenteditable="true"', "") + PLAY.replace(
                "TRACE_DATA", sample
            )
            (ROOT / "scripts/demo.html").write_text(html, encoding="utf8")
            print(
                "Chromium",
                self.browser.version,
                {k: events.count(k) for k in set(events)},
            )

    def test_focus_loss(self):
        self.page.evaluate(
            "()=>document.getElementById('title').addEventListener('input',()=>document.getElementById('desc').focus(),{once:true})"
        )
        self.ui.click("#title")
        with self.assertRaises(KeyboardError):
            self.ui.write("#title", "Không gửi thêm")
        self.assertEqual(self.page.locator("#desc").inner_text(), "Nội dung cũ")

    def test_selection_refused(self):
        self.page.set_content("""<input id="entry" value="Giữ nguyên">
          <script>document.addEventListener("keydown",e=>{if(e.ctrlKey)e.preventDefault()})</script>""")
        self.ui.click("#entry")
        with self.assertRaisesRegex(KeyboardError, "EDITOR_NOT_SELECTED"):
            self.ui.write("#entry", "Mới")
        self.assertEqual(self.page.locator("#entry").input_value(), "Giữ nguyên")

    def test_field_input_and_clear(self):
        self.page.set_content(
            '<input id="entry" value="Cũ"><div contenteditable="true" id="desc">Dòng 1<br>Dòng 2</div>'
        )
        self.ui.field("#entry", "Mưa Đà Lạt")
        self.ui.field("#desc", "")
        self.assertEqual(self.page.locator("#entry").input_value(), "Mưa Đà Lạt")
        self.assertEqual(self.page.locator("#desc").inner_text().strip(), "")

    def test_hidden_target(self):
        self.page.evaluate(
            "()=>{document.getElementById('title').style.display='none'}"
        )
        self.assertIsNone(self.ui.locate("#title"))

    def test_time_and_unicode(self):
        self.page.set_content(
            '<input id="clock" value="16:20"><textarea id="a">Cũ</textarea>'
        )
        self.ui.click("#clock")
        with Editor(self.ui, "#clock") as editor:
            editor.type_text("23:55")
            editor.special("Enter", "Enter", 13)
        self.assertEqual(self.page.locator("#clock").input_value(), "23:55")
        self.ui.click("#a")
        self.ui.write("#a", "Việt Nam 🍀")
        self.assertEqual(self.page.locator("#a").input_value(), "Việt Nam 🍀")

    def test_old_chips(self):
        self.page.set_content("""<ytcp-uploads-dialog><div id="tags-container">
          <ytcp-chip>cũ</ytcp-chip><input type="text" id="text-input" value="đang nhập">
          </div></ytcp-uploads-dialog>
          <script>
          const field=document.getElementById('text-input');
          field.addEventListener('keydown',e=>{
            if(e.key==='Backspace'&&!field.value)field.previousElementSibling?.remove()
            if(e.key==='Enter'&&field.value){
              const el=document.createElement('ytcp-chip');
              el.textContent=field.value;field.before(el);
              field.setRangeText("",0,field.value.length,"end");
            }
          })
          </script>""")
        self.ui.tags(["sông", "Đà"])
        self.assertEqual(
            self.page.locator("ytcp-chip").all_inner_texts(), ["sông", "Đà"]
        )
        self.ui.tags([])
        self.assertEqual(self.page.locator("ytcp-chip").count(), 0)

    def test_covered_and_moving_target(self):
        self.page.set_content("""<button id="a">Nút</button><div id="cover" style="position:fixed;inset:0"></div>
            <script>window.count=0;document.querySelector('#a').addEventListener('click',()=>count++)</script>""")
        self.assertIsNone(self.ui.locate("#a"))
        self.page.evaluate("""()=>{document.getElementById('cover').remove();
          document.getElementById('a').addEventListener('mouseenter',e=>e.target.style.marginLeft='200px')}""")
        with self.assertRaisesRegex(LocalError, "CONTROL_MOVED"):
            self.ui.click("#a")
        self.assertEqual(self.page.evaluate("count"), 0)

    def test_replay(self):
        self.page.goto((ROOT / "scripts/demo.html").as_uri())
        self.page.locator("#stat").filter(has_text="Hoàn tất").wait_for(timeout=25000)
        self.assertEqual(self.page.locator("#title").inner_text(), "Đắk Lắk mùa mưa")
        self.assertEqual(
            self.page.locator("#desc").inner_text(), "Hồ nước xanh\nCà phê chín ☕"
        )
        self.assertGreater(self.page.locator("#box").evaluate("e=>e.scrollTop"), 0)
        self.assertTrue(self.page.locator("#submit").is_visible())

    def test_wrong_receipt_row(self):
        self.page.set_content("""<style>ytcp-video-row,.tablecell-visibility{display:block;height:50px}</style>
        <ytcp-video-row><a href="/video/abcdefghijk" id="video-title">Tập 1</a><div class="tablecell-visibility">Scheduled</div></ytcp-video-row>
        <ytcp-video-row><a href="/video/12345678910" id="video-title">Tập 2</a><div class="tablecell-visibility" title="18:00 1 tháng 1, 2099">Scheduled</div></ytcp-video-row>
        <span>18:00 1 tháng 1, 2099</span>""")

        def brief(fn, reason, *args):
            result = fn()
            if not result:
                raise LocalError(reason)
            return result

        with (
            patch.object(studio, "until", brief),
            patch.object(studio, "stage") as save,
        ):
            with self.assertRaisesRegex(LocalError, "TIME_NOT_CONFIRMED"):
                studio.confirm(
                    self.ui,
                    dict(
                        mode="SCHEDULED",
                        vid="abcdefghijk",
                        title="Tập 1",
                        slot="2099-01-01T18:00+07:00",
                    ),
                )
            save.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
