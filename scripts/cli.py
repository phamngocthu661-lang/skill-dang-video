import argparse, importlib, platform
from store import (
    init,
    need,
    rows,
    put,
    get,
    log,
    lock,
    busy,
    report,
    reason,
    os,
    sys,
    json,
    Path,
)
import monitor, gpm, queue_jobs as q
import management as mg


def port(s):
    n = int(s)
    if not 1024 <= n <= 65535:
        raise argparse.ArgumentTypeError("1024..65535")
    return n


class UsageError(ValueError):
    pass


class ChatParser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def parser(cmd):
    p = ChatParser(prog=cmd + ".py", allow_abbrev=False)
    add = p.add_argument
    if cmd == "check_env":
        add(
            "--probe-chrome",
            action="store_true",
            help="Mở kết nối thử. Chrome có thể yêu cầu cấp quyền điều khiển.",
        )
        ports = p.add_mutually_exclusive_group()
        ports.add_argument("--api-port", type=port)
        ports.add_argument("--auto-port", action="store_true")
    if cmd in ("open_profile", "close_profile", "manage_profile", "scan_channels"):
        add("--profile", required=cmd in ("open_profile", "close_profile"))
    if cmd == "manage_profile":
        add("op", choices=["info", "create", "rename", "delete"])
        add("--name")
        add("--confirm")
    if cmd == "scan_channels":
        add("--live", action="store_true")
    if cmd == "bind_folder":
        add("--alias", required=True)
        for arg in ["name", "profile", "channel", "folder", "handle"]:
            add("--" + arg)
        add("--kind", choices=["short", "video"], default="video")
        add("--kids", choices=["yes", "no"], default="ask")
        add("--disable", action="store_true")
        add("--replace", action="store_true")
    if cmd == "channel_info":
        add("--profile", required=True)
        add("--alias", required=True)
        for name in ["display-name", "topic", "note", "url"]:
            add("--" + name)
    if cmd == "folder_report":
        add("--alias", nargs="+")
    if cmd == "youtube_public":
        add("--alias")
        add("--cached", action="store_true")
    if cmd == "scan_videos":
        add("--alias", required=True, nargs="+")
    if cmd in ("schedule_video", "batch_upload", "upload_video"):
        add("--ids", type=int, nargs="+" if cmd == "batch_upload" else 1, required=True)
        add(
            "--mode",
            type=str.upper,
            choices=["DRAFT", "PUBLIC", "UNLISTED", "PRIVATE", "SCHEDULED"],
            default="SCHEDULED" if cmd == "schedule_video" else "DRAFT",
        )
        add("--at", required=cmd == "schedule_video")
        add("--gap", nargs=2, type=int, default=[10, 20])
        add("--execute", action="store_true")
    if cmd == "status":
        group = p.add_mutually_exclusive_group()
        group.add_argument("--low-stock", action="store_true")
        group.add_argument("--retry", type=int)
        group.add_argument("--reconcile", type=int)
    if cmd == "history":
        add("--published", action="store_true")
    if cmd in ["history", "status"]:
        add("--alias")
        add("--errors", action="store_true")
    if cmd == "stop":
        group = p.add_mutually_exclusive_group()
        group.add_argument("--resume", action="store_true")
        group.add_argument("--cancel", action="store_true")
    return p


def dispatch(cmd, a):
    if cmd == "folder_report":
        import folder_inventory

        return folder_inventory.refresh(a.alias)
    if cmd == "youtube_public":
        import youtube_public

        return youtube_public.report(a.alias, a.cached)
    if cmd == "channel_info":
        return mg.edit_info(a)
    if cmd == "status" and a.low_stock:
        return q.refresh_all(a.alias, force=True)
    if cmd == "history" and a.published:
        return rows(
            "SELECT * FROM publications"
            + (" WHERE alias=?" if a.alias else "")
            + " ORDER BY confirmed_at DESC",
            *([a.alias] if a.alias else []),
        )

    if cmd == "check_env":
        if a.auto_port:
            put("api_port", None)
        elif a.api_port:
            put("api_port", a.api_port)
        missing = []
        for k in (
            "websocket",
            "psutil",
            "win32gui",
            "win32process",
            "win32com.propsys.propsys",
            "studio",
        ):
            try:
                importlib.import_module(k)
            except Exception as exc:
                missing.append([k, reason(exc)])
        try:
            n = len(gpm.refresh())
        except Exception as exc:
            n = reason(exc)
        # Normal health checks must not ask for control of the browser.
        listening = False
        local_chrome = None
        chrome_error = ""
        try:
            from studio_controls import ChromeSession, endpoint

            info = endpoint()
            listening = True
            if a.probe_chrome:
                with ChromeSession(info) as chrome:
                    chrome.call("Browser.getVersion")
                    local_chrome = True
        except Exception as exc:
            chrome_error = reason(exc)
            local_chrome = False
        return dict(
            local_chrome_listening=listening,
            local_chrome_probed=a.probe_chrome,
            local_chrome_connected=local_chrome,
            local_chrome_error=chrome_error,
            python=platform.python_version(),
            windows=os.name == "nt",
            modules_failed=missing,
            gpm=n,
            connection=get("connection"),
            local_chrome_endpoint=(
                Path(os.environ.get("LOCALAPPDATA", ""))
                / "Google/Chrome/User Data/DevToolsActivePort"
            ).is_file(),
        )
    if cmd == "list_profiles":
        return gpm.refresh()
    if cmd == "scan_channels":
        if a.live:
            import studio

            need(a.profile, "Chọn một profile đang chạy")
            need(not busy(), "Đang đăng video")
            return studio.live(a.profile)
        return [x for x in mg.inventory() if not a.profile or x["profile"] == a.profile]
    if cmd in ("open_profile", "close_profile", "manage_profile"):
        if cmd != "manage_profile":
            a.op = "start" if cmd == "open_profile" else "stop"
        need(a.profile or a.op == "create", "Thiếu --profile")
        if a.op in ("rename", "create"):
            need(a.name and a.name.strip(), "Thiếu --name")
        if a.op != "info":
            need(not busy(), "Đang đăng video")
        return gpm.action(a)
    if cmd == "bind_folder":
        need(not busy(), "Đang đăng video")
        row = q.bind(a)
        if row["active"]:
            q.refresh_stock(a.alias)
        return row
    if cmd == "scan_videos":
        result = {}
        for alias in a.alias:
            try:
                result[alias] = q.scan(alias)
            except (OSError, ValueError) as exc:
                info = reason(exc)
                if rows("SELECT 1 FROM links WHERE alias=? AND active=1", alias):
                    mg.scanned(q.link(alias), [], error=info)
                log("Quét " + alias + " · " + info)
                result[alias] = [dict(state="SCAN_ERROR", detail=info)]
        return result
    if cmd in ("upload_video", "batch_upload", "schedule_video"):
        return q.plan(a)
    if cmd == "stop":
        result = q.control(a)
        if a.cancel:
            q.refresh_all()
        return result
    if cmd == "status" and (a.retry or a.reconcile):
        need(not busy(), "Đang đăng video")
        j = q.job(a.retry or a.reconcile)
        if a.retry:
            need(
                j["state"] == "ERROR" and not j["vid"], "Chỉ thử lại trước khi gửi tệp"
            )
            q.change(a.retry, "READY", "Đã trả về danh sách sẵn sàng")
            q.refresh_stock(j["alias"], force=True)
        else:
            import studio

            studio.reconcile(j, q.link(j["alias"]))
    return dict(
        working=busy(),
        paused=get("paused", False),
        jobs=report(a.alias, a.errors),
        events=rows("SELECT at,msg FROM events ORDER BY id DESC LIMIT 12")
        if cmd == "status"
        else [],
    )


def main(cmd):
    for f in [sys.stdout, sys.stderr]:
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8")
    url = None
    extra = {}
    try:
        a = parser(cmd).parse_args()
        init()
        mg.upgrade()
        try:
            url = monitor.ensure()
            print(url, file=sys.stderr, flush=True)
        except Exception as exc:
            extra["monitor_warning"] = reason(exc)
            print(extra["monitor_warning"], file=sys.stderr, flush=True)
        if cmd in [
            "folder_report",
            "youtube_public",
            "status",
            "history",
            "list_profiles",
            "check_env",
            "scan_channels",
        ] and not (getattr(a, "retry", None) or getattr(a, "reconcile", None)):
            result = dispatch(cmd, a)
        else:
            with lock("commands", 2):
                result = dispatch(cmd, a)
        if cmd in (
            "folder_report",
            "scan_videos",
            "bind_folder",
            "status",
            "batch_upload",
            "schedule_video",
            "upload_video",
            "stop",
        ):
            extra["stock"] = mg.stock(
                a.alias if cmd in ("bind_folder", "status") else None
            )
        if cmd == "folder_report" and a.alias:
            for section in ("alerts", "unchecked"):
                extra["stock"][section] = [
                    x for x in extra["stock"][section] if x["alias"] in a.alias
                ]
            extra["stock"]["checked"] = sum(x["remaining"] is not None for x in result)
        if mg.export_warning():
            extra["history_warning"] = mg.export_warning()
        print(
            json.dumps(
                dict(ok=True, monitor=url, result=result, **extra), ensure_ascii=False
            )
        )
    except Exception as exc:
        error = reason(exc)
        if isinstance(exc, UsageError):
            print(
                json.dumps(
                    dict(ok=False, monitor=None, error=error), ensure_ascii=False
                )
            )
            raise SystemExit(2) from exc
        try:
            log(cmd + " · " + error)
        except Exception:
            pass
        print(
            json.dumps(
                dict(ok=False, monitor=url, error=error, **extra), ensure_ascii=False
            )
        )
        raise SystemExit(1)
