"""Kiểm thử độc lập, không gọi GitHub thật, GPM hay YouTube."""

import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import updater as u


class UpdateTests(unittest.TestCase):
    def setUp(self):
        d = self.enterContext(tempfile.TemporaryDirectory())
        self.local = Path(d) / "employee"
        self.src = Path(d) / "release"
        for n in u.CORE | {u.MANIFEST}:
            p = self.local / n
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / n, p)
        self.enterContext(patch.object(u, "ROOT", self.local))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.orig = {n: (self.local / n).read_bytes() for n in u.CORE | {u.MANIFEST}}
        self.marker = "MÁY THỬ • Giữ nguyên"
        self.cfg = {
            "repository": "owner/repo",
            "private": True,
            "branch": "release/v1",
            "marker": self.marker,
        }
        self.secret = b"SKILL_GITHUB_TOKEN=fake_test_token\n"
        self.save(u.CONFIG, u.encode(self.cfg))
        self.save(".env", self.secret)
        self.save("data/cache/db.tmp", b"data")
        self.save("playbooks/local.json", b"{}")
        self.save("references/lich-su-thu.md", b"history")
        self.save("agent_seeds.local.json", b"{}")
        self.save(u.VERSION, u.encode({"commit": "a" * 40}))
        self.save(u.POLICY, u.encode({"preserve": ["data/"]}))
        self.save(u.LOG, b'{"status":"previous"}\n')
        self.prev = {
            n: (self.local / n).read_bytes()
            for n in [
                u.CONFIG,
                ".env",
                "data/cache/db.tmp",
                "playbooks/local.json",
                "references/lich-su-thu.md",
                "agent_seeds.local.json",
                u.POLICY,
            ]
        }
        u.export(self.src)
        self.doc = u.decode((self.src / u.MANIFEST).read_bytes())
        for n in ("README.md", "scripts/check_env.py"):
            b = self.orig[n] + b"\n# v2\n"
            (self.src / n).write_bytes(b)
            self.doc["files"][n] = u.digest(b)
        self.release()
        self.cmd = ["update", "--source-dir", str(self.src)]

    def save(self, n, b):
        p = self.local / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)

    def release(self):
        (self.src / u.MANIFEST).write_bytes(u.encode(self.doc))

    def check_local(self):
        for n, v in self.prev.items():
            self.assertEqual((self.local / n).read_bytes(), v)

    def snapshot(self):
        return {
            p.relative_to(self.local): p.read_bytes()
            for p in self.local.rglob("*")
            if p.is_file()
        }

    def test_01_dry_and_real(self):
        snap = self.snapshot()
        self.assertEqual(u.main(self.cmd + ["--dry-run"]), 0)
        self.assertEqual(snap, self.snapshot())
        self.assertEqual(u.main(self.cmd), 0)
        self.check_local()
        history = (self.local / u.LOG).read_bytes()
        self.assertTrue(history.startswith(b'{"status":"previous"}\n'))
        row = json.loads(history.splitlines()[-1])
        self.assertEqual(row["status"], "Thành công")
        self.assertNotIn(b"fake_test_token", history)
        self.assertEqual(
            set(row["files"]), {"README.md", "scripts/check_env.py", u.MANIFEST}
        )
        with zipfile.ZipFile(row["backup"]) as z:
            self.assertEqual(set(z.namelist()), set(self.orig) | {u.VERSION})
            for n, b in self.orig.items():
                self.assertEqual(z.read(n), b)
        self.assertEqual(u.main(self.cmd), 0)
        self.assertEqual(len(list((self.local / "backups").glob("*.zip"))), 1)

    def test_02_rollback(self):
        orig = u.atomic

        def fail(n, b):
            if n == "scripts/check_env.py" and b != self.orig[n]:
                raise OSError()
            orig(n, b)

        with patch.object(u, "atomic", side_effect=fail):
            self.assertEqual(u.main(self.cmd), 1)
        self.assertEqual(u.old_version(), "a" * 40)
        self.assertFalse((self.local / u.JOURNAL).exists())
        for n, b in self.orig.items():
            self.assertEqual((self.local / n).read_bytes(), b)
        self.assertEqual(
            json.loads((self.local / u.LOG).read_bytes().splitlines()[-1])["status"],
            "Đã khôi phục",
        )
        self.check_local()

    def test_03_preserve_schema_paths_hash(self):
        self.doc["required_config"] = ["new.setting"]
        self.release()
        self.assertEqual(u.main(self.cmd), 1)
        self.doc["required_config"] = []
        self.doc["required_local_files"] = ["extra.local.json"]
        self.release()
        self.assertEqual(u.main(self.cmd), 1)
        self.doc["required_local_files"] = []
        for n in (
            "data/state.db",
            "../README.md",
            ".env",
            "scripts/unknown.py",
            "scripts/../config.local.json",
        ):
            self.doc["files"][n] = "0" * 64
            self.release()
            self.assertEqual(u.main(self.cmd), 1)
            del self.doc["files"][n]
        self.release()
        self.save(u.POLICY, u.encode({"preserve": ["scripts/check_*.py"]}))
        self.assertEqual(u.main(self.cmd), 1)
        self.save(u.POLICY, self.prev[u.POLICY])
        (self.src / "README.md").write_bytes(b"bad content")
        self.assertEqual(u.main(self.cmd), 1)
        self.assertFalse((self.local / "backups").exists())
        self.check_local()
        for n, b in self.orig.items():
            self.assertEqual((self.local / n).read_bytes(), b)

    def test_04_github_pinned_private_public(self):
        from unittest.mock import MagicMock
        from urllib.parse import unquote
        import os

        for private in [True, False]:
            calls = []

            def http(req, **kw):
                calls.append(req)
                if "/commits/" in req.full_url:
                    b = u.encode({"sha": "b" * 40})
                else:
                    url, sha = req.full_url.split("?ref=")
                    self.assertEqual(sha, "b" * 40)
                    b = (self.src / unquote(url.split("/contents/")[1])).read_bytes()
                return io.BytesIO(b)

            client = MagicMock()
            client.open.side_effect = http
            self.save(u.CONFIG, u.encode(dict(self.cfg, private=private)))
            with (
                patch.dict(os.environ, {"SKILL_GITHUB_TOKEN": ""}),
                patch.object(u.urllib.request, "build_opener", return_value=client),
            ):
                self.assertEqual(u.main(["update", "--dry-run"]), 0)
            self.assertEqual(len(calls), 4)
            self.assertTrue(calls[0].full_url.endswith("release%2Fv1"))
            for req in calls:
                self.assertEqual(
                    req.get_header("Authorization"),
                    "Bearer fake_test_token" if private else None,
                )
                self.assertNotIn("fake_test_token", req.full_url)

    def test_cli_auth(self):
        from urllib.parse import unquote
        from subprocess import CompletedProcess

        calls = []

        def api(args, **kw):
            self.assertEqual(
                args[:6], ["gh", "api", "--hostname", "github.com", "--method", "GET"]
            )
            self.assertNotIn("fake_test_token", str(args))
            self.assertNotIn("GH_DEBUG", kw["env"])
            route = args[-1]
            self.assertTrue(route.startswith("repos/owner/repo/"))
            calls.append(route)
            if "/commits/" in route:
                self.assertTrue(route.endswith("release%2Fv1"))
                data = u.encode({"sha": "a" * 40})
            else:
                url, sha = route.split("?ref=")
                self.assertEqual(sha, "a" * 40)
                data = (self.src / unquote(url.split("/contents/")[1])).read_bytes()
            return CompletedProcess(args, 0, stdout=data)

        self.save(u.CONFIG, u.encode(dict(self.cfg, auth="gh")))
        with (
            patch.object(u.shutil, "which", return_value="gh"),
            patch.object(u.subprocess, "run", side_effect=api),
        ):
            self.assertEqual(u.main(["update", "--dry-run"]), 0)
        self.assertEqual(len(calls), 4)
        with patch.object(u.shutil, "which", return_value=None):
            self.assertEqual(u.main(["update"]), 1)
        self.assertFalse((self.local / "backups").exists())
        self.assertEqual(
            (self.local / "README.md").read_bytes(), self.orig["README.md"]
        )

    def test_05_busy_and_conflict(self):
        with u.locked():
            self.assertEqual(u.main(self.cmd), 1)
        self.save("README.md", b"local core changes")
        self.assertEqual(u.main(self.cmd), 1)
        self.assertEqual((self.local / "README.md").read_bytes(), b"local core changes")
        self.assertFalse((self.local / "backups").exists())
        self.check_local()

    def test_06_crash_recovery(self):
        """Giả lập tiến trình mất đột ngột khi đã ghi xong một tệp."""

        def cut(n, b):
            if n == "scripts/check_env.py":
                raise OSError()
            orig(n, b)

        orig = u.atomic
        with (
            patch.object(u, "atomic", side_effect=cut),
            patch.object(u, "recover", side_effect=SystemExit()),
        ):
            self.assertEqual(u.main(self.cmd), 1)
        self.assertTrue((self.local / u.JOURNAL).is_file())
        self.assertNotEqual(
            (self.local / "README.md").read_bytes(), self.orig["README.md"]
        )
        self.assertEqual(u.main(["update", "--recover"]), 0)
        for n, b in self.orig.items():
            self.assertEqual((self.local / n).read_bytes(), b)
        self.assertFalse((self.local / u.JOURNAL).exists())
        self.check_local()
