"""Local regression tests for verified uploads, stock, profile cards and chat."""

import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import store as st
import cli, management as mg, queue_jobs as q, studio, worker


class Management(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(st, "DATA", self.tmp / "data"))
        st.init()
        self.folder = self.tmp / "videos"
        self.folder.mkdir()
        self.link("A")
        self.file = self.folder / "cá.mp4"
        self.file.write_bytes(b"sample")
        self.vid = "AbCdEfG1234"

    def link(self, alias):
        st.run(
            "INSERT INTO links VALUES(?,?,?,?,?,?,'short','no',1)",
            alias,
            "p1",
            "UC" + alias * 22,
            "Kênh " + alias,
            "@kenh" + alias,
            str(self.folder),
        )

    def command(self, name, *args):
        return cli.dispatch(name, cli.parser(name).parse_args(list(args)))

    def invoke(self, name, *args):
        with (
            patch.object(sys, "argv", [name, *args]),
            patch.object(cli.monitor, "ensure", return_value="local"),
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            cli.main(name)
        return json.loads(out.getvalue())

    def test_threshold_and_duplicate(self):
        for i in range(1, 4):
            (self.folder / f"{i}.mp4").write_bytes(str(i).encode())
        (self.folder / "copy.mp4").write_bytes(b"sample")
        (self.folder / "da_dang").mkdir()
        (self.folder / "da_dang" / "old.mp4").write_bytes(b"old")
        for n in (4, 3, 2, 1, 0):
            result = self.invoke("status", "--low-stock")["result"]
            row = mg.inventory()[0]
            self.assertEqual(row["remaining"], n)
            self.assertEqual(
                row["level"], "empty" if not n else "low" if n <= 3 else "normal"
            )
            self.assertEqual(len(result["alerts"]), int(n <= 3))
            if n <= 3:
                self.assertEqual(
                    result["alerts"][0]["alert"], "Sắp hết video – cần tạo thêm"
                )
            if n > 1:
                (self.folder / f"{n - 1}.mp4").unlink()
            if n == 1:
                self.file.unlink()
                (self.folder / "copy.mp4").unlink()
        self.assertEqual(st.report(), [])

    def test_persist_export_duplicate_and_profiles(self):
        self.assertEqual(
            self.invoke("scan_videos", "--alias", "A")["stock"]["alerts"][0][
                "remaining"
            ],
            1,
        )
        q.change(1, "PUBLIC", "ok", self.vid)
        q.change(1, "PUBLIC", "ok", self.vid)
        receipt = self.command("history", "--published", "--alias", "A")
        self.assertEqual(len(receipt), 1)
        self.assertEqual(receipt[0]["profile"], "p1")
        self.assertEqual(receipt[0]["filename"], self.file.name)
        self.assertTrue(receipt[0]["confirmed_at"].endswith("+07:00"))
        self.assertEqual(mg.inventory()[0]["remaining"], 0)
        self.assertTrue(self.file.exists())
        with (st.DATA / mg.CSV_FILE).open(encoding="utf-8-sig", newline="") as stream:
            export = list(csv.reader(stream))
        self.assertEqual(len(export), 2)
        self.assertIn(self.vid, export[1])
        self.file.rename(self.folder / "renamed.mp4")
        self.assertEqual(q.scan("A")[0]["state"], "DUPLICATE_PUBLISHED")
        self.link("B")
        self.assertEqual(q.scan("B")[0]["state"], "READY")
        st.run("DELETE FROM jobs WHERE alias='A'")
        st.init()
        self.assertEqual(q.scan("A")[0]["state"], "DUPLICATE_PUBLISHED")
        self.assertEqual([l["remaining"] for l in mg.inventory()], [0, 1])

    def test_history_guard_on_preview(self):
        q.scan("A")
        q.change(1, "PRIVATE", "ok", self.vid)
        st.run("UPDATE jobs SET state='READY',vid=''")
        with self.assertRaisesRegex(ValueError, "Đã đăng"):
            self.command("upload_video", "--ids", "1", "--mode", "public")
        self.assertEqual(mg.inventory()[0]["posted"], 1)
        self.assertEqual(mg.inventory()[0]["remaining"], 0)

    def test_invalid_video_id_rolls_back(self):
        q.scan("A")
        with self.assertRaises(ValueError):
            q.change(1, "PUBLIC", "ok", "bad")
        self.assertEqual(q.job(1)["state"], "READY")
        self.assertEqual(st.rows("SELECT * FROM publications"), [])

    def test_retry_and_ambiguous(self):
        q.scan("A")
        q.change(1, "ERROR", "before submit")
        self.assertEqual(self.command("history", "--published"), [])
        self.command("status", "--retry", "1")
        self.assertEqual(mg.inventory()[0]["remaining"], 1)
        q.change(1, "REVIEW", "unknown")
        with self.assertRaises(ValueError):
            self.command("status", "--retry", "1")
        self.assertEqual(self.command("history", "--published"), [])
        self.assertEqual(mg.inventory()[0]["remaining"], 0)

    def test_schedule_and_public(self):
        q.scan("A")
        st.run("UPDATE jobs SET mode='SCHEDULED',slot='2020-01-01T18:00+07:00'")
        q.change(1, "SCHEDULED", "ok", self.vid)
        self.assertEqual(mg.inventory()[0]["scheduled"], 1)
        self.assertEqual(self.command("history", "--published"), [])
        u = Mock()
        u.inventory.return_value = dict(
            complete=True, rows=[dict(id=self.vid, title="cá", visibility="Public")]
        )
        with patch.object(studio, "enter", return_value=contextlib.nullcontext(u)):
            self.command("status", "--reconcile", "1")
        self.assertEqual(mg.inventory()[0]["scheduled"], 0)
        self.assertEqual(q.job(1)["state"], "PUBLIC")
        self.assertEqual(len(self.command("history", "--published")), 1)

    def test_legacy(self):
        (self.folder / "b.mp4").write_bytes(b"b")
        q.scan("A")
        st.run(
            "UPDATE jobs SET state='PUBLIC',vid=?,detail='Từ lịch sử cũ, chưa xác minh lại' WHERE id=1",
            self.vid,
        )
        st.run(
            "UPDATE jobs SET state='PRIVATE',vid='12345678901',detail='Đã xác minh trong Studio · 12345678901' WHERE id=2"
        )
        mg.upgrade()
        mg.upgrade()
        row = mg.inventory()[0]
        self.assertEqual((row["posted"], row["imported"], row["remaining"]), (1, 1, 0))
        self.assertEqual(
            self.command("history", "--published")[0]["vid"], "12345678901"
        )

    def test_metadata_updates(self):
        original = q.link("A")
        args = ["--alias", "A", "--profile", "p1"]
        self.invoke(
            "channel_info",
            *args,
            "--display-name",
            "Kênh mẫu",
            "--topic",
            "Đập",
            "--note",
            "Buổi sáng",
            "--url",
            "https://www.youtube.com/@kenhA",
        )
        self.command("channel_info", *args, "--note", "Chiều")
        l = st.snapshot()["links"][0]
        self.assertEqual(
            (l["display_name"], l["note"], l["topic"]), ("Kênh mẫu", "Chiều", "Đập")
        )
        self.assertEqual(q.link("A"), original)
        for pair in (
            ["--profile", "p2", "--note", "x"],
            ["--url", "javascript:alert(1)"],
            ["--url", "https://youtube.com.evil/@abc"],
            ["--url", "https://youtube.com/channel/UC" + "B" * 22],
        ):
            with self.assertRaises(ValueError):
                self.command("channel_info", *args, *pair)

    def test_locked_csv(self):
        q.scan("A")
        with patch.object(mg.os, "replace", side_effect=PermissionError("locked")):
            q.change(1, "UNLISTED", "ok", self.vid)
        self.assertTrue(mg.export_warning())
        self.assertEqual(q.job(1)["state"], "UNLISTED")
        self.assertEqual(mg.inventory()[0]["posted"], 1)
        mg.upgrade()
        self.assertFalse(mg.export_warning())
        self.assertIn(self.vid, (st.DATA / mg.CSV_FILE).read_text("utf-8-sig"))

    def test_unknown_and_disabled(self):
        q.scan("A")
        self.folder.rename(self.tmp / "gone")
        self.link("B")
        st.run("UPDATE links SET active=0 WHERE alias='B'")
        r = self.invoke("status", "--low-stock")["result"]
        self.assertEqual(len(r["alerts"]), 0)
        self.assertEqual(r["unchecked"][0]["alias"], "A")
        self.assertEqual(len(r["unchecked"]), 1)
        self.assertIsNone(mg.inventory("A")[0]["remaining"])

    def test_post_confirm_refresh_and_closed_browser(self):
        q.scan("A")
        st.run("UPDATE jobs SET state='QUEUED',mode='PUBLIC'")

        def execute(j, l):
            (self.folder / "arrived.mp4").write_bytes(b"next")
            j["vid"] = self.vid
            u = Mock()
            u.inventory.return_value = dict(
                rows=[dict(id=self.vid, title="cá", visibility="Public")]
            )
            studio.confirm(u, j)
            raise OSError("close failed")

        with patch.object(studio, "execute", execute):
            worker.work()
        self.assertEqual(q.job(1)["state"], "PUBLIC")
        self.assertEqual(mg.inventory("A")[0]["remaining"], 1)
        self.assertIn("Sắp hết video", str(st.snapshot()["events"]))

    def test_scan_scheduled_draft_zero(self):
        (self.folder / "more.mp4").write_bytes(b"another")
        q.scan("A")
        q.change(1, "SCHEDULED", "ok", self.vid)
        q.change(2, "DRAFT", "ok", "12345678901")
        q.scan("A")
        row = mg.inventory()[0]
        self.assertEqual(
            (row["scheduled"], row["drafts"], row["posted"], row["remaining"]),
            (1, 1, 0, 0),
        )
        self.assertEqual(row["level"], "empty")
