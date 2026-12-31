"""No profile changes and no YouTube connection."""

import sys, tempfile, unittest, socket, shutil, subprocess, json, http.client
from pathlib import Path
from unittest.mock import patch
from argparse import Namespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import store as st, queue_jobs as q, worker, gpm, studio, cli


class Cases(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(setattr, st, "DATA", st.DATA)
        base = Path(self.tmp.name)
        st.DATA = base / "data"
        st.init()
        self.folder = base / "Video"
        self.folder.mkdir()
        st.run(
            "INSERT INTO links VALUES('TEST','test','UC123','Tên','@ten',?,'short','no',1)",
            str(self.folder),
        )
        for k in [1, 2, 10]:
            (self.folder / f"{k}.mp4").write_bytes(str(k).encode())

    def plan(self, *ids):
        return cli.parser("batch_upload").parse_args(
            ["--mode", "scheduled", "--at", "2099-01-01 18:00", "--ids", *map(str, ids)]
        )

    def test_duplicates(self):
        first = q.scan("TEST")
        self.assertEqual([d["file"] for d in first], ["1.mp4", "2.mp4", "10.mp4"])
        self.assertEqual(q.scan("TEST"), first)
        q.change(1, "PUBLIC", "done", "12345678901")
        (self.folder / "1.mp4").write_bytes(b"x")
        self.assertTrue(q.scan("TEST")[0]["state"].startswith("DUPLICATE"))
        self.assertEqual(len(st.report()), 3)

    def test_metadata(self):
        (self.folder / "1.json").write_text(
            '{"title":"Bài 1", "tags":["test"]}', encoding="utf8"
        )
        self.assertEqual(q.scan("TEST")[0]["title"], "Bài 1")

    def test_preview(self):
        q.scan("TEST")
        a = self.plan(3, 1)
        r = q.plan(a)["preview"]
        self.assertEqual([z["id"] for z in r], [3, 1])
        self.assertTrue(10 <= int(r[1]["slot"][14:16]) <= 20)
        self.assertFalse(st.rows("SELECT id FROM jobs WHERE state!='READY'"))
        with self.assertRaises(ValueError):
            q.plan(self.plan(1, 1))

    def test_pause(self):
        q.scan("TEST")
        a = self.plan(2, 1)
        a.execute = True
        with patch.object(q, "launch", return_value=Namespace(pid=1)):
            q.plan(a)
        seen = []

        def submit(j, l):
            seen.append(j["id"])
            q.change(j["id"], "SCHEDULED", "ok")
            st.put("paused", True)

        with patch.object(studio, "execute", submit):
            worker.work()
            self.assertEqual(seen, [2])
            self.assertEqual(q.job(1)["state"], "QUEUED")
            st.put("paused", False)
            worker.work()
            self.assertEqual(seen, [2, 1])

    def test_interrupted(self):
        q.scan("TEST")
        a = self.plan(2, 1)
        a.execute = True
        with patch.object(q, "launch", return_value=Namespace(pid=1)):
            q.plan(a)

        def fail(j, l):
            q.change(j["id"], "SUBMITTING", "pending")
            raise ValueError("test")

        with patch.object(studio, "execute", fail):
            worker.work()
        self.assertEqual(q.job(2)["state"], "REVIEW")
        self.assertTrue(st.get("paused"))
        self.assertEqual(q.job(1)["state"], "QUEUED")
        with self.assertRaises(ValueError):
            q.plan(self.plan(2))

    def test_offline(self):
        with patch.object(gpm, "port_open", return_value=False):
            with self.assertRaises(RuntimeError):
                gpm.refresh()
            self.assertIn("mất kết nối", st.get("connection"))

    def test_ambiguous(self):
        with self.assertRaises(ValueError):
            gpm.resolve("p", [dict(id="1", name="p"), dict(id="2", name="P")])

    def test_invalid_path(self):
        with self.assertRaises(FileNotFoundError):
            q.bind(
                Namespace(
                    alias="X",
                    disable=False,
                    profile="x",
                    channel="x",
                    handle="@x",
                    name="x",
                    folder=self.folder / "missing",
                )
            )

    def test_collision(self):
        copy = Path(self.tmp.name) / "copy"
        shutil.copytree(ROOT / "scripts", copy / "scripts")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            sock.listen()
            occupied = sock.getsockname()[1]
            p = subprocess.Popen(
                [sys.executable, "-B", str(copy / "scripts/monitor.py"), str(occupied)],
                stdout=subprocess.PIPE,
                encoding="utf8",
            )
            try:
                url = p.stdout.readline().strip()
                port = int(url.split(":")[-1])
                self.assertNotEqual(occupied, port)
                for method, path, code in [
                    ("GET", "/", 200),
                    ("GET", "/state", 200),
                    ("POST", "/state", 501),
                    ("GET", "/data/state.db", 404),
                ]:
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
                    conn.request(method, path)
                    r = conn.getresponse()
                    self.assertEqual(r.status, code)
                    raw = r.read()
                    if path == "/state" and code == 200:
                        self.assertEqual(json.loads(raw)["jobs"], [])
                    conn.close()
            finally:
                p.terminate()
                p.wait(timeout=5)
                p.stdout.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
