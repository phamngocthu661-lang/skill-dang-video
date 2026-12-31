"""Local GPM API, no other controller or background dependency."""

from store import need, stamp, rows, put, get, log, valid_id, time, json, Path
import http.client, urllib.parse, socket
from discovery import (
    DEFAULT_PORTS,
    HTTP_PORT_FILE_PATHS,
    extract_cdp_port_from_start_data,
    sort_profiles_stable,
    scan_gpm_browser_processes,
)


def port_open(p):
    try:
        with socket.create_connection(("127.0.0.1", int(p)), 0.18):
            return True
    except OSError:
        return False


def request(port, path, params=None, body=None, timeout=4):
    conn = http.client.HTTPConnection("127.0.0.1", int(port), timeout=timeout)
    try:
        q = urllib.parse.urlencode(
            {k: v for k, v in (params or {}).items() if v is not None}
        )
        data = json.dumps(body).encode() if body is not None else None
        conn.request(
            "POST" if data else "GET",
            path + ("?" + q if q else ""),
            data,
            {"Content-Type": "application/json"},
        )
        r = conn.getresponse()
        need(r.status == 200, "API HTTP " + str(r.status))
        return json.loads(r.read())
    finally:
        conn.close()


def discover():
    ports = [get("api_port")] if get("api_port") else []
    if not ports:
        for p in HTTP_PORT_FILE_PATHS:
            try:
                ports.append(int(Path(p).read_text("utf-8-sig").strip()))
            except (OSError, ValueError):
                pass
        ports += DEFAULT_PORTS
    for p in dict.fromkeys(ports):
        if not 1 <= p <= 65535 or not port_open(p):
            continue
        for v in ["v1", "v3"]:
            try:
                base = "/api/" + v
                j = request(p, base + "/groups", dict(page=1, page_size=1), timeout=1.5)
                if isinstance(j, dict) and j.get("success") and "data" in j:
                    return p, base
            except (OSError, ValueError, http.client.HTTPException):
                pass
    raise RuntimeError("GPM_OFFLINE — mở GPM Login, bật Local API hoặc kiểm tra cổng")


class Client:
    def __init__(self):
        self.port, self.base = discover()

    def call(self, path, params=None, body=None, timeout=8):
        data = request(self.port, self.base + path, params, body, timeout)
        need(
            data.get("success") is True, "GPM từ chối " + path + " — kiểm tra GPM Login"
        )
        return data.get("data")

    def profiles(self):
        found = {}
        for n in range(1, 10001):
            data = self.call(
                "/profiles", dict(page=n, page_size=500, sort=0, search="")
            )
            batch = data if isinstance(data, list) else data["data"]
            for r in batch:
                pid = valid_id(str(r["id"]))
                need(pid not in found, "Lỗi phân trang GPM")
                found[pid] = {
                    "id": pid,
                    "name": str(r.get("name") or r.get("profile_name") or pid),
                    "group": str(r.get("group_id") or ""),
                    "created_at": r.get("created_at", ""),
                    "seq_no": r.get("seq_no")
                    if str(r.get("seq_no", "")).isdigit()
                    else None,
                }
            if isinstance(data, list):
                if len(batch) < 500:
                    break
            elif n >= int(data.get("last_page") or 1):
                break
        else:
            raise ValueError("Danh sách GPM vượt giới hạn phân trang")
        live = scan_gpm_browser_processes(False)
        out = sort_profiles_stable(list(found.values()))
        for i, r in enumerate(out, 1):
            info = live.get(r["id"], {})
            cdp = info.get("cdp_port")
            r.update(
                index=i,
                running=bool(info.get("root_pid")),
                cdp_listening=bool(info.get("root_pid") and cdp and port_open(cdp)),
            )
            r.pop("created_at")
        return out

    def resolve(self, s):
        profiles = self.profiles()
        return resolve(s, profiles)

    def start(self, pid):
        p = self.resolve(pid)
        if not p["running"]:
            d = (
                self.call(
                    "/profiles/start/" + p["id"], dict(window_scale=1.0), timeout=45
                )
                or {}
            )
            expected = extract_cdp_port_from_start_data(d)
        else:
            expected = 0
        for _ in range(60):
            info = scan_gpm_browser_processes(False).get(p["id"], {})
            port = info.get("cdp_port")
            if port and port_open(port) and info.get("root_pid"):
                need(not expected or port == expected, "Cổng profile không khớp")
                return info
            time.sleep(0.35)
        raise RuntimeError("Không xác minh được cổng CDP của profile " + p["id"])


def resolve(s, items):
    exact = [p for p in items if p["id"] == s]
    if exact:
        return exact[0]
    hits = [p for p in items if p["name"].casefold() == s.casefold()]
    need(len(hits) == 1, "Tên profile trùng hoặc không tồn tại. Hãy dùng ID")
    return hits[0]


def refresh():
    try:
        cl = Client()
        profiles = cl.profiles()
        put("profiles", profiles)
        put("connection", "GPM kết nối qua cổng " + str(cl.port))
        return profiles
    except Exception:
        put("connection", "GPM mất kết nối · chưa xác minh trạng thái chạy")
        raise
    finally:
        put("checked", stamp())


def action(a):
    c = Client()
    if a.op == "create":
        d = c.call(
            "/profiles/create",
            body=dict(
                name=a.name,
                browser_type=1,
                os_type=1,
                webrtc_mode=1,
                timezone_base_on_ip=True,
                is_language_base_on_ip=True,
            ),
        )
        result = dict(created=d.get("id"), name=a.name)
    else:
        p = c.resolve(a.profile)
        pid = p["id"]
        result = p
        if a.op == "start":
            c.start(pid)
        elif a.op == "stop":
            c.call("/profiles/stop/" + pid, timeout=30)
        elif a.op == "rename":
            c.call("/profiles/update/" + pid, body={"name": a.name})
        elif a.op == "info":
            return p
        elif a.op == "delete":
            need(
                a.confirm == pid
                and not p["running"]
                and not rows("SELECT alias FROM links WHERE profile=?", pid),
                "Cần đúng ID xác nhận, profile đã đóng và chưa gắn kênh",
            )
            c.call("/profiles/delete/" + pid, {"mode": "soft"})
    log("GPM " + a.op + " · " + str(result.get("name")))
    try:
        current = refresh()
        if a.op not in ["create", "delete"]:
            result = resolve(pid, current)
            if a.op == "stop" and result["running"]:
                result["warning"] = "GPM chưa xác nhận đã đóng profile"
    except Exception:
        result["warning"] = "Đã gửi lệnh, cần quét lại GPM"
    return result
