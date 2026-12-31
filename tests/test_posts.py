import json
from unittest.mock import patch
from test_agents import Base, cs, ag, st
import post_queue as pq
import community_worker as worker
from datetime import timedelta
from community_controls import match


class Posts(Base):
    def setUp(self):
        super().setUp()
        ag.update(self.l, {}, True)
        self.c = self.enterContext(cs.db())
        self.p = self.tmp / "posts.jsonl"
        self.rows = [
            dict(
                id=f"P{i:03}",
                alias="KENH_01",
                at=(st.now() + timedelta(days=i)).strftime("%Y-%m-%d %H:%M"),
                text="Bài số " + str(i),
            )
            for i in range(1, 21)
        ]

    def load(self, n=20, b="batch"):
        self.p.write_text(
            "\n".join(json.dumps(v) for v in self.rows[:n]), encoding="utf-8"
        )
        pq.ingest(self.c, self.l, b, self.p)

    def go(self, send):
        plan = pq.preview(self.c, self.l, "batch")
        with patch.object(worker, "rest"):
            return pq.run_batch(self.c, self.l, "batch", plan["confirm"], send)

    def test_twenty(self):
        self.load()
        out = self.go(lambda l, r, start: start() or "post_" + r["id"])
        self.assertEqual(out["pending"], 0)
        self.assertTrue(all(x["state"] == "da_hen_lich" for x in out["items"]))
        self.go(lambda *a: self.fail("repeat"))
        with self.assertRaises(ValueError):
            self.load(2, "again")

    def test_atomic(self):
        self.rows.append(self.rows[0])
        with self.assertRaises(ValueError):
            self.load(21)
        self.rows[1]["text"] = "  BÀI   SỐ 1 "
        with self.assertRaises(ValueError):
            self.load(2)
        self.assertFalse(pq.read_batch(self.c, self.l, "batch"))
        self.assertTrue(
            self.c.execute("select 1 from log where state='loi'").fetchone()
        )

    def test_timeout(self):
        self.load(2)

        def lost(l, r, start):
            start()
            raise TimeoutError("Mất kết nối")

        with self.assertRaises(RuntimeError):
            self.go(lost)
        self.assertEqual(
            [x["state"] for x in pq.read_batch(self.c, self.l, "batch")],
            ["can_doi_chieu", "cho_dang"],
        )
        with self.assertRaises(ValueError):
            self.go(lost)

    def test_image(self):
        self.rows[0]["image"] = "../secret.jpg"
        with self.assertRaises(ValueError):
            self.load(1)
        self.rows[0]["image"] = "anh.jpg"
        p = self.tmp / "anh.jpg"
        p.write_bytes(b"\xff\xd8\xffone")
        self.load(1)
        p.write_bytes(b"\xff\xd8\xfftwo")
        with self.assertRaises(RuntimeError):
            self.go(lambda *a: self.fail())
        self.assertEqual(pq.read_batch(self.c, self.l, "batch")[0]["state"], "loi")

    def test_pause_and_identity(self):
        self.load(1)
        worker.control(True)
        with self.assertRaises(ValueError):
            self.go(lambda *a: self.fail())
        self.assertFalse(match("https://www.youtube.com/@khac/posts", self.l, "posts"))
        self.assertTrue(match("https://www.youtube.com/@ten/posts", self.l, "posts"))
        self.assertFalse(
            match(
                "https://studio.youtube.com.evil/channel/"
                + self.l["channel"]
                + "/comments",
                self.l,
                "comments",
            )
        )
