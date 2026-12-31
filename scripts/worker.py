"""Single sequential worker, including all native file pickers."""

from store import init, rows, put, get, log, lock, reason
from queue_jobs import change, job, link
import management as mg


def work():
    import studio

    from visible_cursor import continuous_pointer

    with lock("queue"), continuous_pointer(), studio.batch_connections():
        while True:
            with lock("commands", 15):
                if get("paused"):
                    break
                q = rows("SELECT * FROM jobs WHERE state='QUEUED' ORDER BY rowid")
                if not q:
                    break
                order = get("order", [])
                j = min(
                    q,
                    key=lambda x: (
                        order.index(x["id"]) if x["id"] in order else len(order)
                    ),
                )
                i = j["id"]
                mg.check_new(j)
                change(i, "CHECKING", "Đang xác minh profile và kênh")
            try:
                studio.execute(j, link(j["alias"]))
            except Exception as exc:
                cur = job(i)
                if cur["state"] in (*mg.FINAL, "DRAFT", "SCHEDULED"):
                    log("Đã lưu kết quả trước khi gặp lỗi · " + reason(exc))
                    put("paused", True)
                    break
                state = (
                    "ERROR"
                    if cur["state"] == "CHECKING" and not cur["vid"]
                    else "REVIEW"
                )
                change(i, state, reason(exc))
                put("paused", True)
                break
        log("Đã dừng hàng chờ" if get("paused") else "Đã xử lý hết hàng chờ")


if __name__ == "__main__":
    init()
    try:
        work()
    except Exception as e:
        log("Worker · " + reason(e))
