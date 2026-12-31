from test_browser import BrowserBridge, sync_playwright
import unittest
from unittest.mock import patch
import studio_controls
from community_controls import CommunityUI
import community_posts
import store as st
from datetime import timedelta


@unittest.skipUnless(sync_playwright, "Playwright Chromium")
class Interface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(headless=True)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page(
            timezone_id="Asia/Ho_Chi_Minh", viewport=dict(width=1100, height=760)
        )
        self.addCleanup(self.page.close)
        self.enterContext(patch.object(studio_controls, "require_foreground"))
        self.ui = CommunityUI(
            BrowserBridge(self.page),
            None,
            dict(hwnd=0, url=self.page.evaluate("location.origin+location.pathname")),
            {},
        )
        self.ui.verified = True

    def test_schedule(self):
        t = (st.now() + timedelta(days=2)).replace(hour=16, minute=30)
        row = dict(body="Cá vàng nhỉ?", at=t.isoformat(), image="", fingerprint="fake")
        self.page.set_content("""<html><meta charset="utf-8"><ytd-backstage-post-creation-box-renderer><textarea></textarea>
<button id="dropdown-button" onclick="document.querySelector('dialog').showModal()">Chọn</button></ytd-backstage-post-creation-box-renderer>
<dialog role="dialog"><input type="text" aria-label="Ngày" value="01/01/2024"><input type="text" aria-label="Giờ" value="08:00">GMT+07:00
<button onclick="if(event.isTrusted){this.closest('dialog').close();document.querySelector('[role=status]').textContent='Đã lên lịch bài đăng'}">Lên lịch</button></dialog>
<div role="status"></div></html>""")
        events = []
        self.assertIn(
            "verified", community_posts.compose(self.ui, row, lambda: events.append(1))
        )
        self.assertEqual(events, [1])
        self.assertEqual(self.page.locator("textarea").input_value(), row["body"])
        self.assertEqual(
            self.page.locator("input").first.input_value(), t.strftime("%d/%m/%Y")
        )
        self.assertEqual(self.page.locator("input").last.input_value(), "16:30")

    def test_comments(self):
        import comment_scan as scan, community_comments as cc

        self.page.set_content(
            """<ytcp-comment-thread data-reply-count="0"><a href="https://www.youtube.com/watch?v=abcdefghijk&amp;lc=samplecomment">Ngày</a><div id="content-text">Quá hay!</div><button id="like-button" aria-pressed="false" onclick="if(event.isTrusted)this.setAttribute('aria-pressed','true')">Like</button></ytcp-comment-thread>"""
        )
        items, missed = scan.collect(self.ui, 1)
        self.assertEqual(
            (items[0]["cid"], items[0]["vid"], missed),
            ("samplecomment", "abcdefghijk", 0),
        )
        row = dict(items[0], action="like")
        events = []
        cc.act(self.ui, row, lambda: events.append(1))
        self.assertEqual(events, [1])
        with self.assertRaises(Exception):
            cc.act(self.ui, row, lambda: events.append(2))
        self.assertEqual(events, [1])

    def test_real_reply(self):
        import comment_scan as scan, community_comments as cc

        self.page.set_content("""<ytcp-comment-thread data-reply-count="0"><a href="https://www.youtube.com/watch?v=abcdefghijk&amp;lc=samplecomment">Ngày</a><div id="content-text">Hay quá!</div>
        <button onclick="document.querySelector('#reply-form').hidden=false">Trả lời</button>
        <div hidden id="reply-form"><textarea></textarea><button onclick="if(event.isTrusted){document.querySelector('#replies #comment-text').textContent=document.querySelector('textarea').value;this.closest('ytcp-comment-thread').setAttribute('creator-replied','')}">Phản hồi</button></div>
        <div id="replies"><span id="comment-text"></span></div></ytcp-comment-thread>""")
        items, _ = scan.collect(self.ui, 1)
        row = dict(items[0], action="reply", reply="Cảm ơn bạn!")
        events = []
        with self.assertRaises(Exception):
            cc.act(self.ui, dict(row, body="Đã sửa"), lambda: events.append(0))
        cc.act(self.ui, row, lambda: events.append(1))
        self.assertEqual(events, [1])
        self.assertEqual(
            self.page.locator("#replies #comment-text").inner_text(), row["reply"]
        )

    def test_button_changed(self):
        import comment_scan as scan, community_comments as cc

        self.page.set_content(
            """<ytcp-comment-thread data-reply-count="0"><a href="https://www.youtube.com/watch?v=abcdefghijk&amp;lc=abctest">Hôm nay</a><div id="content-text">♥</div><button aria-pressed="false" aria-label="Thả tim" id="heart-button" onclick="document.title='clicked'">Tim</button></ytcp-comment-thread>"""
        )
        items, _ = scan.collect(self.ui, 1)
        row = dict(items[0], action="heart")

        def replaced():
            self.page.evaluate(
                """()=>{let b=document.getElementById('heart-button');b.id='new-button';b.setAttribute('aria-label','Xoá')}"""
            )

        with self.assertRaisesRegex(Exception, "Nút tương tác đã thay đổi"):
            cc.act(self.ui, row, replaced)
        self.assertNotEqual(self.page.title(), "clicked")

    def test_heart(self):
        import comment_scan as scan, community_comments as cc

        self.page.set_content(
            """<ytcp-comment-thread data-reply-count="0"><a href="https://www.youtube.com/watch?v=abcdefghijk&amp;lc=abctest">Ngày</a><div id="content-text">♥</div><button aria-pressed="false" id="heart-button" onclick="if(event.isTrusted)this.setAttribute('aria-pressed','true')">Thả tim</button></ytcp-comment-thread>"""
        )
        items, _ = scan.collect(self.ui, 1)
        row = dict(items[0], action="heart")
        events = []
        cc.act(self.ui, row, lambda: events.append(1))
        self.assertEqual(events, [1])
        self.assertTrue(scan.visible(self.ui)[0]["hearted"])
