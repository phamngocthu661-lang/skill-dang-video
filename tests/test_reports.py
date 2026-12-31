"""Network-free regression tests for the two chat reports and the public API cache."""

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock, call
import contextlib
import io
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import store as st
import management as mg
import queue_jobs as q
import cli
import folder_inventory as fi
import youtube_public as yt


class Reports(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(st, "DATA", self.temp / "data"))
        st.init()
        self.root = self.temp / "videos"
        self.root.mkdir()
        self.cid = "UC" + "a" * 22
        self.video = "a1234567890"
        self.link("A", self.cid)
        self.sleep = self.enterContext(patch.object(yt.time, "sleep"))
        self.enterContext(
            patch.object(yt, "api_key", return_value="dummy-private-value")
        )
        self.conn = self.enterContext(patch.object(yt.http.client, "HTTPSConnection"))
        self.enterContext(
            patch.object(cli.monitor, "ensure", return_value="http://localhost:1234")
        )

    def test_public_without_time_and_second_batch(self):
        self.root = self.temp / "VIDEO_28_12_2026" / "channel"
        self.root.mkdir(parents=True)
        other = self.temp / "VIDEO_29_12_2026" / "channel"
        other.mkdir(parents=True)
        (other / "v2.mp4").write_bytes(b"v2")
        (self.root / "v1.mp4").write_bytes(b"v1")
        st.run("UPDATE links SET folder=?", str(self.root))
        q.scan("A")
        st.run("UPDATE jobs SET state='DRAFT', vid=?", self.video)
        st.put(
            "report_days",
            {
                self.cid: dict(
                    folder=str(self.root),
                    batches=[other.parent.name, other.parent.name, ".."],
                )
            },
        )
        yt.save(
            self.cid,
            {"returned": 1},
            [dict(vid=self.video, status="public", published_at=None)],
        )
        row = fi.refresh()[0]
        self.assertEqual(
            (
                row["files_total"],
                row["files_posted"],
                row["files_extra"],
                row["remaining"],
            ),
            (2, 1, 1, 0),
        )
        self.assertIsNone(row["groups"]["posted"][0]["published_at"])
        self.assertEqual(len(st.rows("select * from jobs")), 1)
        self.assertEqual(st.rows("select state from jobs")[0]["state"], "DRAFT")
        self.assertTrue(st.snapshot()["jobs"][0]["public_match"])
        self.assertFalse(st.rows("select * from publications"))
        (self.root / "v1.mp4").write_bytes(b"changed")
        row = fi.refresh()[0]
        self.assertEqual(row["groups"]["review"][0]["prior_vid"], self.video)
        self.assertEqual(row["files_posted"], 0)
        self.assertEqual(row["remaining"], 0)
        st.put("report_days", {})
        self.assertEqual(fi.refresh()[0]["files_total"], 1)

    def link(self, alias, cid):
        st.run(
            "INSERT INTO links VALUES(?,?,?,?,?,?,'short','no',1)",
            alias,
            "profile",
            cid,
            "Kênh " + alias,
            "@" + alias,
            str(self.root),
        )

    def add(self, path, content=None):
        f = self.root / path
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_bytes(content if content is not None else path.encode())
        return f

    def command(self, cmd, *args):
        with (
            patch.object(sys, "argv", [cmd, *args]),
            contextlib.redirect_stdout(io.StringIO()) as out,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            cli.main(cmd)
        return json.loads(out.getvalue())

    def scan(self):
        l = fi.refresh(["A"])[0]
        self.assertEqual(l["files_total"], sum(len(g) for g in l["groups"].values()))
        return l

    def test_real_files_all_depths_and_renames(self):
        p = self.add("root.MP4")
        self.add("b/inside/v.mov")
        self.add("b/inside/Da_Dang/y.webm")
        self.add("b/inside/Da_Dang/x/z.avi", b"root.MP4")
        self.add("b/sub.m4v")
        self.add("other.mkv")
        self.add("ignored.jpg")
        a = self.command("folder_report", "--alias", "A")
        r = a["result"][0]
        self.assertEqual(
            (r["files_total"], r["files_review"], r["remaining"]), (6, 3, 3)
        )
        self.assertEqual(a["stock"]["alerts"][0]["alias"], "A")
        self.assertEqual(st.report(), [])
        self.assertTrue(p.exists())
        p.rename(self.root / "renamed.MP4")
        self.assertEqual(self.scan()["remaining"], 3)
        self.conn.assert_not_called()

    def test_matching_time_rename_archive_and_removal(self):
        p = self.add("old.mp4")
        q.scan("A")
        q.change(1, "PUBLIC", "studio", self.video)
        (self.root / "da_dang").mkdir()
        moved = self.root / "da_dang" / "renamed.mp4"
        p.rename(moved)
        r = self.scan()["groups"]["posted"][0]
        self.assertTrue(r["confirmed_at"])
        self.assertIsNone(r["published_at"])
        self.assertEqual(r["name"], "renamed.mp4")
        yt.save(
            self.cid,
            {},
            [
                dict(
                    vid=self.video,
                    status="public",
                    published_at="2026-03-04T12:05:01+07:00",
                )
            ],
        )
        self.assertEqual(
            self.scan()["groups"]["posted"][0]["published_at"],
            "2026-03-04T12:05:01+07:00",
        )
        moved.unlink()
        self.assertEqual(self.scan()["files_total"], 0)
        self.assertEqual(mg.inventory()[0]["posted"], 1)

    def test_one_alias_only_and_bad_alias(self):
        self.link("B", "UC" + "b" * 22)
        fi.refresh()
        self.assertEqual(
            [
                v["alias"]
                for v in self.command("folder_report", "--alias", "B")["stock"][
                    "alerts"
                ]
            ],
            ["B"],
        )
        with self.assertRaises(ValueError):
            fi.refresh(["missing"])
        with self.assertRaises(ValueError):
            yt.report("bad")

    def test_conflicts_and_errors(self):
        self.add("a/x.mp4")
        self.add("b/x.mp4")
        self.add("new.mp4", b"")
        self.add("new2.mp4")
        (self.root / "new2.json").write_text("{")
        self.assertEqual(self.scan()["files_review"], 4)
        with patch.object(fi, "paths", side_effect=PermissionError("cannot open")):
            row = fi.refresh()[0]
        self.assertFalse(row["alert"])
        self.assertIsNone(row["remaining"])
        self.assertNotIn("groups", row)

    def test_csv_only(self):
        p = self.add("a.mp4")
        with (st.DATA / mg.CSV_FILE).open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["ID kênh", "SHA-256"])
            w.writerow(
                [
                    self.cid,
                    q.sha(p),
                    "A",
                    "p1",
                    "abc",
                    p.name,
                    "a",
                    self.video,
                    "PUBLIC",
                    st.stamp(),
                ]
            )
        self.assertEqual(self.scan()["groups"]["review"][0]["status"], "CSV")

    def test_queue_counts_no_rewrite(self):
        self.add("a.mp4")
        self.add("b.mp4")
        self.add("c.mp4")
        q.scan("A")
        q.change(1, "DRAFT", "test", self.video)
        q.change(2, "SCHEDULED", "test", "b1234567890")
        before = st.rows("select * from jobs")
        row = self.scan()
        self.assertEqual((row["files_unpublished"], row["remaining"]), (3, 1))
        self.assertEqual(before, st.rows("select * from jobs"))
        st.run("update jobs set state='QUEUED' where id=3")
        self.assertEqual(mg.inventory()[0]["remaining"], 0)

    def test_api_key_absent_does_not_connect(self):
        with patch.object(yt, "api_key", return_value=""):
            r = self.command("youtube_public")["result"]
        self.assertIn("YOUTUBE_API_KEY", r["channels"][0]["error"])
        self.assertFalse(r["complete"])
        self.assertFalse(yt.report(cache_only=True)["complete"])
        self.conn.assert_not_called()

    def channel(self, cid):
        return dict(
            items=[
                dict(
                    id=cid,
                    snippet=dict(title="Thử"),
                    statistics=dict(
                        hiddenSubscriberCount=True,
                        subscriberCount="77",
                        viewCount="1942",
                        videoCount="2",
                    ),
                    contentDetails=dict(relatedPlaylists=dict(uploads="UU" + cid[2:])),
                )
            ]
        )

    def video_data(self, vid, cid):
        return dict(
            id=vid,
            snippet=dict(
                title="Thử", publishedAt="2026-01-02T22:01:00Z", channelId=cid
            ),
            status=dict(privacyStatus="public"),
            statistics=dict(viewCount="0"),
            contentDetails=dict(duration="PT1M2S"),
        )

    def replies(self, *docs):
        results = []
        for doc in docs:
            response = Mock()
            response.status = doc if isinstance(doc, int) else 200
            response.read.return_value = json.dumps(doc).encode()
            results.append(response)
        self.conn.return_value.getresponse.side_effect = results

    def test_public_only_pages_cache_and_missing_values(self):
        other = "c1234567890"
        self.replies(
            self.channel(self.cid),
            {
                "items": [{"contentDetails": {"videoId": self.video}}],
                "nextPageToken": "p2",
            },
            {"items": [{"contentDetails": {"videoId": other}}]},
            dict(
                items=[
                    self.video_data(self.video, self.cid),
                    self.video_data(other, "UC" + "b" * 22),
                ]
            ),
        )
        result = self.command("youtube_public", "--alias", "A")["result"]
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["requests"], 4)
        row = result["channels"][0]
        self.assertIsNone(row["summary"]["subscribers"])
        self.assertEqual(row["videos"][0]["views"], 0)
        self.assertIsNone(row["videos"][0]["likes"])
        self.assertEqual(row["videos"][1]["status"], "unknown")
        self.assertEqual(row["videos"][0]["published_at"], "2026-01-03T05:01:00+07:00")
        self.assertEqual(yt.report()["requests"], 0)
        self.assertEqual(
            yt.report(cache_only=True)["channels"][0]["videos"], row["videos"]
        )
        self.assertEqual(st.snapshot()["links"][0]["yt"]["summary"]["views"], 1942)
        self.assertNotIn("dummy-private-value", str(st.snapshot()))
        for req in self.conn.return_value.request.call_args_list:
            self.assertEqual(req.args[0], "GET")
            self.assertNotIn("dummy-private-value", req.args[1])
            self.assertEqual(
                req.kwargs["headers"]["X-Goog-Api-Key"], "dummy-private-value"
            )
        self.assertEqual(self.conn.return_value.request.call_count, 4)

    def test_public_pages_batched(self):
        ids = [str(n).zfill(11) for n in range(51)]
        first = [dict(contentDetails=dict(videoId=i)) for i in ids[:50]]
        self.replies(
            self.channel(self.cid),
            dict(items=first, nextPageToken="more"),
            dict(items=[dict(contentDetails=dict(videoId=ids[50]))]),
            dict(items=[]),
            dict(items=[]),
        )
        r = yt.report()
        self.assertEqual(r["requests"], 5)
        batch = [
            parse_qs(urlparse(req.args[1]).query)["id"][0].split(",")
            for req in self.conn.return_value.request.call_args_list
            if "/videos?" in req.args[1]
        ]
        self.assertEqual([len(b) for b in batch], [50, 1])

    def test_stop_on_quota_and_retain_last_good(self):
        self.link("B", "UC" + "b" * 22)
        yt.save(self.cid, {"title": "old"}, [])
        st.run("DELETE FROM yt_attempts")
        self.replies(403)
        result = yt.report()
        self.assertFalse(result["complete"])
        self.assertEqual(result["requests"], 1)
        self.assertEqual(result["channels"][0]["summary"]["title"], "old")
        self.assertEqual(result["channels"][1]["source"], "skipped")
        self.assertEqual(yt.report("B")["requests"], 0)

    def test_order_throttling_and_inactive(self):
        other = "UC" + "b" * 22
        self.link("B", other)
        self.link("C", "UC" + "c" * 22)
        st.run("UPDATE links SET active=0 where alias='C'")
        self.replies(
            self.channel(self.cid), dict(items=[]), self.channel(other), dict(items=[])
        )
        self.assertEqual(yt.report()["requests"], 4)
        self.assertIn(call(yt.CHANNEL_GAP), self.sleep.call_args_list)
        self.assertEqual(self.sleep.call_args_list.count(call(yt.GAP)), 3)
        with self.assertRaises(ValueError):
            yt.report("C")

    def test_scheduled_past_due(self):
        self.add("scheduled.mp4")
        q.scan("A")
        st.run("UPDATE jobs SET slot='2020-01-01T18:00+07:00'")
        q.change(1, "SCHEDULED", "test", self.video)
        r = self.scan()
        self.assertEqual(r["groups"]["review"][0]["status"], "OVERDUE")
        self.assertEqual(r["files_unpublished"], 0)
        self.assertEqual(r["remaining"], 0)
        yt.save(self.cid, {}, [yt.render_video(self.video_data(self.video, self.cid))])
        self.assertEqual(self.scan()["files_posted"], 1)
        self.assertEqual(st.rows("SELECT state FROM jobs")[0]["state"], "SCHEDULED")
        self.conn.assert_not_called()

    def test_expired_cache_never_triggers_requests(self):
        yt.save(self.cid, {}, [yt.render_video(self.video_data(self.video, self.cid))])
        st.run("UPDATE yt_cache SET checked='2020-01-01T18:00:00+07:00'")
        self.assertIsNone(yt.report(cache_only=True)["channels"][0]["summary"])
        self.assertEqual(st.rows("SELECT * FROM yt_public_dates"), [])
        self.conn.assert_not_called()

    def test_missing_publish_date(self):
        video = self.video_data(self.video, self.cid)
        del video["snippet"]["publishedAt"]
        v = yt.render_video(video)
        yt.save(self.cid, dict(title="test"), [v])
        self.assertIsNone(yt.cached(self.cid, True)["videos"][0]["published_at"])

    def test_repeated_token_preserves_cache(self):
        self.replies(
            self.channel(self.cid),
            dict(items=[], nextPageToken="p"),
            dict(items=[], nextPageToken="p"),
        )
        self.assertFalse(yt.report()["complete"])
        self.assertIsNone(yt.cached(self.cid)["summary"])
        self.assertEqual(self.conn.return_value.request.call_count, 3)
