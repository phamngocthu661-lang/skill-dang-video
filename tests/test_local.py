"""Isolated checks for monitor, CLI, job state and input event ownership."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from http.client import HTTPConnection
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cli
import monitor
import store
import queue_jobs as q
from human_actions import utf16_units


class LocalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(store, "DATA", self.tmp / "db"))
        store.init()

    def test_input_ownership(self):
        forbidden = (
            "Input.dispatch",
            "Input.insertText",
            "SendInput(",
            ".fill(",
            ".set_input_files(",
            ".type(",
            ".evaluate_handle(",
            ".scrollIntoView(",
            ".scrollBy(",
            ".scrollTo(",
            "execCommand(",
        )
        for p in (ROOT / "scripts").glob("*.py"):
            if p.name == "human_actions.py":
                continue
            for token in forbidden:
                self.assertNotIn(token, p.read_text("utf8"), str(p))
        self.assertEqual(utf16_units("🍀"), [0xD83C, 0xDF40])

    def test_documented_commands(self):
        import re
        import shlex

        seen = set()
        for code in re.findall(
            r"`([a-z_]+\.py[^\n`]*)`", (ROOT / "SKILL.md").read_text("utf8")
        ):
            words = shlex.split(code)
            if words[0] == "keyboard_entry.py":
                continue
            self.assertTrue((ROOT / "scripts" / words[0]).is_file())
            cli.parser(words[0][:-3]).parse_args(words[1:])
            seen.add(words[0])
        self.assertTrue(
            {
                "schedule_video.py",
                "list_profiles.py",
                "bind_folder.py",
                "scan_videos.py",
                "stop.py",
                "check_env.py",
            }
            <= seen
        )

    def test_legacy_keyboard(self):
        from keyboard_entry import KeyboardSession
        from human_actions import Editor

        class FakeSocket:
            def __init__(self):
                self.keys = []

            def send(self, data):
                self.request = json.loads(data)
                if self.request["method"] == "Input.dispatchKeyEvent":
                    self.keys.append(self.request["params"])

            def recv(self):
                return json.dumps(
                    {
                        "id": self.request["id"],
                        "result": {"result": {"objectId": "field", "value": True}},
                    }
                )

        socket = FakeSocket()
        with KeyboardSession(socket) as session:
            self.assertIsInstance(session, Editor)
            session.type_text("Đắk", True, False)
        self.assertEqual(
            [e["key"] for e in socket.keys if e["type"] == "keyDown"],
            ["a", "Backspace", "Đ", "ắ", "k"],
        )

    def test_cli(self):
        for args, status in [
            (["--help"], 0),
            (["--api-port", "9495", "--auto-port"], 2),
        ]:
            result = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/check_env.py"), *args],
                capture_output=True,
                timeout=8,
            )
            self.assertEqual(result.returncode, status)
            if status == 2:
                self.assertFalse(json.loads(result.stdout)["ok"])

    def bind(self, folder):
        args = cli.parser("bind_folder").parse_args(
            [
                "--folder",
                str(folder),
                "--profile",
                "chrome:Default",
                "--channel",
                "UC" + "x" * 22,
                "--alias",
                "TEST",
                "--name",
                "Tin",
                "--handle",
                "@tin",
                "--kids",
                "no",
            ]
        )
        q.bind(args)

    def test_folder_state(self):
        a, b = self.tmp / "a", self.tmp / "b"
        a.mkdir()
        b.mkdir()
        self.bind(a)
        (a / "x.mp4").write_bytes(b"test")
        i = q.scan("TEST")[0]["id"]
        self.bind(b)
        self.assertEqual(q.job(i)["state"], "STALE")
        (b / "x.mp4").write_bytes(b"test")
        (b / "y.mp4").write_bytes(b"test")
        (b / "z.mp4").write_bytes(b"")
        result = q.scan("TEST")
        self.assertEqual(
            [j["state"] for j in result], ["READY", "DUPLICATE_CONTENT", "INVALID_FILE"]
        )
        self.assertEqual(result[0]["id"], i)
        self.assertEqual(Path(q.job(i)["path"]), b / "x.mp4")
        store.run(
            "UPDATE jobs SET mode='SCHEDULED',slot='2099-01-01T18:00+07:00' WHERE id=?",
            i,
        )
        q.change(i, "DRAFT", "Đối chiếu", "abcdefghijk")
        self.assertEqual((q.job(i)["mode"], q.job(i)["slot"]), ("DRAFT", ""))

    def test_monitor(self):
        for state in ("READY", "QUEUED", "UPLOADING", "REVIEW"):
            store.run(
                "INSERT INTO jobs(alias,title,state,updated,detail) VALUES(?,?,?,?,?)",
                "TEST",
                "Tiếng Việt",
                state,
                store.stamp(),
                "Đang tải 55%",
            )
        self.assertEqual(len(store.report(errors=True, working=False)), 2)
        self.assertEqual(len(store.report(errors=True, working=True)), 1)
        server = ThreadingHTTPServer(("127.0.0.1", 0), monitor.Handler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.assertTrue(monitor.online(server.server_port))
        conn = HTTPConnection("127.0.0.1", server.server_port, timeout=4)
        self.addCleanup(conn.close)
        for path, content in [
            ("/", "/demo"),
            ("/demo", "Phát lại"),
            ("/state", "Tiếng Việt"),
        ]:
            conn.request("GET", path)
            res = conn.getresponse()
            self.assertEqual(res.status, 200)
            data = res.read().decode()
            self.assertIn(content, data)
            if path == "/state":
                row = next(
                    j for j in json.loads(data)["jobs"] if j["state"] == "UPLOADING"
                )
                self.assertTrue(row["interrupted"])
                self.assertEqual(row["percent"], 55)
        conn.request("GET", "/state", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(conn.getresponse().status, 403)


if __name__ == "__main__":
    unittest.main()
