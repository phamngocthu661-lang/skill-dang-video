"""Exercise the upload workflow without sending any data to YouTube."""

import contextlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import studio
import store
import queue_jobs as q


class SimulatedStudio:
    def __init__(self, mode, verified=True):
        self.opened = False
        self.mode = mode
        self.choice = ""
        self.verified = verified
        self.fields = ["Tên tệp", ""]
        self.kids = False
        self.vid = "AbCdEfG1234"
        self.done = False
        self.clicks = []
        self.scheduled = [
            "1 thg 1, 2099",
            "18:00",
            "Lên lịch",
            "false",
            True,
            -420,
            "Múi giờ",
            0,
        ]
        self.w = {}

    def inventory(self):
        if not self.done:
            return dict(rows=[], complete=True, empty=True)
        return dict(
            rows=[dict(id=self.vid, title=self.fields[0], visibility=self.mode)],
            complete=True,
            empty=False,
        )

    def menu_item(self, *args):
        pass

    def guard(self):
        pass

    def locate(self, s):
        return [20, 20]

    def hover(self, s):
        self.hovered = s

    def click(self, s):
        self.clicks.append(s)
        if "VIDEO_MADE" in s:
            self.kids = True
        if "role=radio" in s:
            self.choice = s
        if s.endswith(("#done-button", "#close-button", "dialog-close-button")):
            self.done = True
            self.opened = False

    def progress(self):
        if self.opened:
            return dict(id=self.vid, fields=self.fields, clear=True, saved=True)
        return None

    def field(self, s, v):
        self.fields[int("description" in s)] = v

    def tags(self, t):
        self.values = t

    def js(self, s):
        if "getTimezoneOffset" in s:
            return self.scheduled
        if "VIDEO_MADE" in s:
            return self.kids
        if "PREMIERE" in s:
            return False
        if "ariaChecked" in s:
            return bool(self.choice)
        if "ytcp-video-share-dialog" in s:
            return ""
        if "aria-describedby" in s:
            return (
                self.verified
                and self.hovered == "row"
                and json.loads(s.rsplit("})(", 1)[1][:-1])
                == ["row", "18:00 1 tháng 1, 2099", self.vid]
            )
        if "#done-button" in s:
            return {
                "Public": "Publish",
                "Private": "Save",
                "Unlisted": "Save",
                "Scheduled": "Lên lịch",
            }[self.mode]
        if "normalize" in s:
            return "Tập thử"
        raise AssertionError(s)

    def call(self, *a):
        pass


def fast(fn, code, *a):
    result = fn()
    studio.check(result, code)
    return result


class Workflow(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(setattr, store, "DATA", store.DATA)
        base = Path(self.temp.name)
        store.DATA = base / "data"
        store.init()
        f = base / "episode.mp4"
        f.write_bytes(b"test video")
        f.with_suffix(".json").write_text(
            json.dumps(
                {"title": "Tập thử", "description": "Xem trước", "tags": ["tập"]}
            ),
            encoding="utf8",
        )
        store.run(
            "INSERT INTO links VALUES('QA','example','dummy','QA','@qa',?,'short','no',1)",
            str(base),
        )
        q.scan("QA")
        self.link = q.link("QA")

    def perform(self, mode, expected, verified=True, zone=-420):
        j = q.job(1)
        j["mode"] = mode
        j["slot"] = "2099-01-01T18:00+07:00" if mode == "SCHEDULED" else ""
        u = SimulatedStudio(expected, verified)
        u.scheduled[5] = zone

        def picker(w, p, submit):
            self.assertEqual(p.name, "episode.mp4")
            submit()
            self.assertEqual(q.job(1)["state"], "SUBMITTING")
            u.opened = True

        with (
            patch.object(studio, "enter", return_value=contextlib.nullcontext(u)),
            patch.object(studio, "native_file", picker),
            patch.object(studio, "until", fast),
            patch.object(studio, "select", return_value="row"),
            patch.object(studio.time, "sleep"),
        ):
            studio.execute(j, self.link)
        self.assertEqual(q.job(1)["state"], mode)
        self.assertEqual(q.job(1)["vid"], u.vid)
        self.assertTrue(u.kids)
        self.assertEqual(u.fields, ["Tập thử", "Xem trước"])
        self.assertEqual(u.values, ["tập"])
        self.assertEqual(
            u.clicks.count("ytcp-uploads-dialog #done-button"), int(mode != "DRAFT")
        )

    def test_draft(self):
        self.perform("DRAFT", "Draft")

    def test_schedule(self):
        self.perform("SCHEDULED", "Scheduled")

    def test_private(self):
        self.perform("PRIVATE", "Private")

    def test_public(self):
        self.perform("PUBLIC", "Public")

    def test_unlisted(self):
        self.perform("UNLISTED", "Unlisted")

    def test_invalid_zone(self):
        with self.assertRaisesRegex(studio.LocalError, "DATE_TIME_OR_ZONE"):
            self.perform("SCHEDULED", "Scheduled", zone=0)
        self.assertNotEqual(q.job(1)["state"], "SCHEDULED")

    def test_receipt_missing(self):
        with self.assertRaisesRegex(studio.LocalError, "TIME_NOT_CONFIRMED"):
            self.perform("SCHEDULED", "Scheduled", False)
        self.assertNotEqual(q.job(1)["state"], "SCHEDULED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
