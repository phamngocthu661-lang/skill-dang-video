import unittest, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import store as st
import community_store as cs
import channel_agent as ag


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.addCleanup(setattr, st, "DATA", st.DATA)
        self.tmp = Path(t.name)
        st.DATA = self.tmp / "data"
        st.init()
        for n, c in enumerate(("UC" + str(i) * 22 for i in range(5)), 1):
            st.run(
                "insert into links values(?,?,?,?,?,?,?,?,1)",
                f"KENH_{n:02}",
                "test",
                c,
                "Kênh " + str(n),
                "@ten",
                str(self.tmp / "videos"),
                "short",
                "ask",
            )
        self.l = cs.linked("KENH_01")


class Agents(Base):
    def test_seed(self):
        values = [ag.update(l, {}, True) for l in cs.linked()]
        self.assertEqual(len(set(x["name"] for x in values)), 5)
        self.assertTrue(all(x["post_example"] and x["reply_example"] for x in values))
        with self.assertRaises(ValueError):
            ag.update(self.l, {}, True)

    def test_edit(self):
        old = ag.update(self.l, {}, True)
        new = ag.update(self.l, dict(voice="Điềm tĩnh, nói ngắn gọn"))
        self.assertEqual(ag.load(self.l)["voice"], new["voice"])
        self.assertEqual(new["name"], old["name"])
        self.assertEqual(new["revision"], 2)
        self.assertEqual(st.rows("select * from jobs"), [])

    def test_identity(self):
        with self.assertRaises(ValueError):
            cs.linked("../unknown")
        ag.update(self.l, {}, True)
        with self.assertRaises(ValueError):
            ag.update(self.l, dict(channel="other"))
        st.run("update links set active=0")
        with self.assertRaises(ValueError):
            cs.linked("KENH_01")
