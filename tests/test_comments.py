from pathlib import Path
from test_agents import Base, cs, ag, st
import comment_scan as scan, community_comments as cc, video_context as vc
import queue_jobs


class Comments(Base):
    def setUp(self):
        super().setUp()
        self.a = ag.update(self.l, {}, True)
        self.c = self.enterContext(cs.db())
        self.x = dict(cid="Abcd12345", vid="Abcdefghijk", body="Hay quá!")

    def scan(self, **kw):
        return scan.scan(self.c, self.l, [dict(self.x, **kw)])

    def test_groups(self):
        for s, g in [
            ("Hay quá!", "khen"),
            ("Hay quá nhưng vì sao?", "cau_hoi"),
            ("😍", "cam_xuc"),
            ("Nhà mình cũng nuôi cá", "chia_se"),
            ("Zalo 0901234567", "bo_qua"),
            ("Cho uống thuốc nào?", "nhay_cam"),
            ("click https://abc.vn", "bo_qua"),
        ]:
            self.assertEqual(scan.classify(s), g)
        self.assertEqual(self.scan(own=True)[0]["state"], "bo_qua")

    def test_approval(self):
        r = self.scan()[0]
        self.assertFalse(self.scan())
        self.assertEqual(self.a["reply_example"], r["reply"])
        i = r["id"]
        with self.assertRaises(ValueError):
            cc.plan(self.c, self.l, [i])
        cc.review(self.c, self.l, i, reply="Cảm ơn bạn!")
        plan = cc.plan(self.c, self.l, [i])
        with self.assertRaises(ValueError):
            cc.send(self.c, self.l, [i], False, "old", None)
        cc.send(
            self.c, self.l, [i], False, plan["confirm"], lambda l, r, start: start()
        )
        self.assertFalse(self.scan(body="Khác"))
        with self.assertRaises(ValueError):
            cc.plan(self.c, self.l, [i])

    def test_auto(self):
        i = self.scan(body="♥")[0]["id"]
        plan = cc.plan(self.c, self.l, [i], True)

        def lost(l, r, start):
            start()
            raise TimeoutError()

        with self.assertRaises(TimeoutError):
            cc.send(self.c, self.l, [i], True, plan["confirm"], lost)
        self.assertEqual(cc.get(self.c, self.l, i)["state"], "can_doi_chieu")
        with self.assertRaises(ValueError):
            cc.review(self.c, self.l, i)

    def test_no_script(self):
        r = self.scan(body="Tại sao cá vàng ngoi lên mặt nước?")[0]
        self.assertEqual((r["state"], r["reply"]), ("cho_duyet", ""))
        with self.assertRaises(ValueError):
            cc.review(self.c, self.l, r["id"], "reply", "Không rõ")
        with self.assertRaises(ValueError):
            cc.plan(self.c, self.l, [r["id"]], True)

    def test_script(self):
        root = self.tmp / "BATCH" / "KENH"
        folder = root / "t01"
        master = self.tmp / "KICH_BAN" / "KENH" / "t01"
        for p in (folder, master):
            p.mkdir(parents=True)
            (p / "LOI_KE.txt").write_text(
                "Cá vàng ngoi lên mặt nước vì nước không đủ oxy.", encoding="utf8"
            )
        p = folder / "t.mp4"
        p.write_bytes(b"clip")
        st.run("update links set folder=? where alias=?", str(root), self.l["alias"])
        self.l = cs.linked(self.l["alias"])
        st.run(
            "insert into jobs(channel,vid,sha,path) values(?,?,?,?)",
            self.l["channel"],
            self.x["vid"],
            queue_jobs.sha(p),
            str(p),
        )
        p.write_bytes(b"new")
        with self.assertRaises(ValueError):
            vc.context(self.l, self.x["vid"])
        p.write_bytes(b"clip")
        with self.assertRaises(ValueError):
            vc.context(cs.linked("KENH_02"), self.x["vid"])
        r = self.scan(body="Tại sao cá vàng ngoi lên mặt nước?")[0]
        self.assertIn("không đủ oxy", r["reply"])
        with self.assertRaises(ValueError):
            cc.plan(self.c, self.l, [r["id"]], True)
        cc.review(self.c, self.l, r["id"])
        ag.update(self.l, dict(voice="Nhẹ nhàng"))
        with self.assertRaises(ValueError):
            cc.plan(self.c, self.l, [r["id"]])

    def test_rescan(self):
        i = self.scan()[0]["id"]
        cc.review(self.c, self.l, i)
        self.assertEqual(self.scan(), [])
        self.assertEqual(self.scan(body="Đã sửa!")[0]["state"], "cho_duyet")
        self.assertEqual(self.scan(body="Đã sửa!", answered=True)[0]["state"], "bo_qua")

    def test_guide(self):
        import shlex, re, community_cli

        doc = (Path(__file__).resolve().parents[1] / "HUONG_DAN_SU_DUNG.md").read_text(
            "utf-8"
        )
        commands = re.findall(r"python -B scripts/community_cli.py ([^\x60\r\n]+)", doc)
        self.assertGreaterEqual(len(commands), 18)
        for args in commands:
            community_cli.parser().parse_args(shlex.split(args))

    def test_negative(self):
        for s in ["😡", "👎", "🤬", "💔"]:
            self.assertEqual(scan.classify(s), "nhay_cam")
