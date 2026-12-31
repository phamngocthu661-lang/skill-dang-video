"""Serialize keyboard ownership with the existing video worker."""

from contextlib import contextmanager
import time, random
import community_store as cs
import store as st
from store import need


def stop_file():
    return cs.root() / "paused"


def control(pause):
    if pause:
        cs.atomic(stop_file(), st.stamp())
    else:
        stop_file().unlink(missing_ok=True)
    return dict(paused=stop_file().exists())


def check(l):
    need(not stop_file().exists(), "Đã tạm dừng tác vụ cộng đồng")
    need(cs.linked(l["alias"]) == l, "Liên kết kênh đã thay đổi")


def rest(l, a, b):
    end = time.monotonic() + random.uniform(a, b)
    while time.monotonic() < end:
        need(not stop_file().exists(), "Đã tạm dừng tác vụ cộng đồng")
        time.sleep(min(1, max(0, end - time.monotonic())))
    check(l)


@contextmanager
def owner(l):
    with st.lock("queue"):
        with st.lock("commands", 3):
            check(l)
            need(
                not st.rows(
                    "select id from jobs where state in ('QUEUED','CHECKING','UPLOADING','SAVING','SUBMITTING')"
                ),
                "Hàng đợi video đang chạy hoặc cần đối chiếu",
            )
        yield
