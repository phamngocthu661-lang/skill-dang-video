from test_agents import Base, ag, cs
from community_status import overview
import comment_scan


class Report(Base):
    def test_report(self):
        self.assertEqual(overview([self.l])["channels"], [])
        ag.update(self.l, {}, True)
        with cs.db() as c:
            comment_scan.scan(
                c,
                self.l,
                [
                    dict(vid="abc12345678", cid="hello123", body="Rất hay!"),
                    dict(vid="abc12345678", cid="hello456", body="Vì sao vậy?"),
                ],
            )
        data = overview([self.l])
        self.assertEqual(data["channels"][0]["comments"], dict(nhap=1, cho_duyet=1))
        self.assertEqual(len(data["events"]), 3)
        self.assertNotIn("memory", str(data))
        self.assertFalse(overview([cs.linked("KENH_02")])["comments"])
