"""Cập nhật Core có kiểm soát. Chỉ dùng thư viện chuẩn, không khởi động Studio."""

import argparse
import contextlib
import datetime as dt
import fnmatch
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "update-manifest.json"
CONFIG = "config.local.json"
POLICY = "update_preserve.json"
LOG = "update_history.jsonl"
VERSION = "version.local.json"
JOURNAL = ".update-pending.json"
MAX = 4 * 1024 * 1024
# Chốt danh sách ở máy nhận. Không cho manifest tải về tự mở rộng quyền ghi.
CORE = frozenset(
    """
.gitattributes
.gitignore
CAI_DAT_MAY_MOI.md
HUONG_DAN_SU_DUNG.md
README.md
SKILL.md
config.example.json
examples/posts_20.jsonl
references/studio.md
requirements.txt
scripts/batch_upload.py
scripts/bind_folder.py
scripts/channel_agent.py
scripts/channel_info.py
scripts/check_env.py
scripts/cli.py
scripts/close_profile.py
scripts/comment_scan.py
scripts/community_cli.py
scripts/community_comments.py
scripts/community_controls.py
scripts/community_posts.py
scripts/community_status.py
scripts/community_store.py
scripts/community_worker.py
scripts/cursor_smoke.py
scripts/demo.html
scripts/discovery.py
scripts/folder_inventory.py
scripts/folder_report.py
scripts/gpm.py
scripts/history.py
scripts/human_actions.py
scripts/keyboard_entry.py
scripts/list_profiles.py
scripts/manage_profile.py
scripts/management.py
scripts/monitor.html
scripts/monitor.py
scripts/open_profile.py
scripts/post_queue.py
scripts/queue_jobs.py
scripts/scan_channels.py
scripts/scan_videos.py
scripts/schedule_video.py
scripts/status.py
scripts/stop.py
scripts/store.py
scripts/studio.py
scripts/studio_account.py
scripts/studio_controls.py
scripts/studio_details.py
scripts/updater.py
scripts/upload_video.py
scripts/video_context.py
scripts/visible_cursor.py
scripts/worker.py
scripts/youtube_public.py
tests/test_account_session.py
tests/test_agents.py
tests/test_browser.py
tests/test_comments.py
tests/test_community_report.py
tests/test_community_ui.py
tests/test_local.py
tests/test_management.py
tests/test_posts.py
tests/test_reports.py
tests/test_skill.py
tests/test_studio.py
tests/test_studio_notes.py
tests/test_updater.py
update_preserve.example.json
""".split()
)
DEFAULTS = [
    "data/",
    "agent_seeds.local.json",
    "config.local.json",
    ".env*",
    "credentials.*",
    "*.pem",
    "*.key",
    "tokens/",
    "secrets/",
    ".cache/",
    "playbook/",
    "local/",
    "profiles/",
    "*.local.*",
    "config.*.local.json",
    ".venv/",
    "venv/",
    ".git/",
    "backups/",
    "playbooks/",
    "logs/",
    "cache/",
    "**/__pycache__/",
    "*.pyc",
    "references/lich-su-*.md",
    "*.db*",
    "*.sqlite*",
    "*.lock",
    LOG,
    POLICY,
    JOURNAL,
    ".update.lock",
]


class Stop(Exception):
    pass


def require(ok, msg):
    if not ok:
        raise Stop(msg)


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (
        json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    ).encode()


def decode(data):
    def unique(pairs):
        d = dict(pairs)
        require(len(d) == len(pairs), "Tệp JSON chứa khóa trùng.")
        return d

    try:
        value = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique)
    except (ValueError, UnicodeError):
        raise Stop("Sai cú pháp JSON hoặc mã hóa UTF-8.") from None
    require(isinstance(value, dict), "Cần một đối tượng JSON.")
    return value


def target(rel, base=None):
    # Chặn cả junction, symlink, hard link và đường dẫn thay thế trên Windows.
    p = ROOT if base is None else base
    for part in rel.split("/"):
        require(
            re.fullmatch(r"[A-Za-z0-9_.-]+", part)
            and part not in (".", "..")
            and not part.endswith("."),
            "Tên tệp không hợp lệ.",
        )
        p = p / part
        try:
            st = p.lstat()
        except FileNotFoundError:
            continue
        require(
            not stat.S_ISLNK(st.st_mode)
            and not getattr(st, "st_file_attributes", 0) & 1024,
            "Gặp liên kết hoặc junction tại " + rel,
        )
        require(
            stat.S_ISDIR(st.st_mode) or (stat.S_ISREG(st.st_mode) and st.st_nlink == 1),
            "Tệp đặc biệt hoặc liên kết cứng tại " + rel,
        )
    return p


def read(rel, base=None):
    p = target(rel, base)
    require(
        p.is_file() and p.stat().st_size <= MAX, "Thiếu tệp hoặc tệp quá lớn: " + rel
    )
    return p.read_bytes()


def optional(rel):
    return read(rel) if target(rel).exists() else None


def atomic(rel, data):
    p = target(rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, target(rel))
    finally:
        temp.unlink(missing_ok=True)


def rules():
    values = decode(optional(POLICY) or b"{}").get("preserve", [])
    require(
        isinstance(values, list)
        and all(isinstance(x, str) and x.strip() for x in values),
        "Kiểm tra preserve trong " + POLICY,
    )
    return list(dict.fromkeys(DEFAULTS + values))


def protected(name, patterns):
    for pat in patterns:
        pat = pat.lower().replace("\\", "/")
        if fnmatch.fnmatchcase(name.lower(), pat + "*" if pat.endswith("/") else pat):
            return True
    return False


def check_manifest(data):
    doc = decode(data)
    require(
        doc.get("format") == 1 and doc.get("skill") == "skill-dang-video",
        "Sai skill hoặc định dạng bản phát hành.",
    )
    fs = doc.get("files")
    require(
        isinstance(fs, dict) and set(fs) == CORE,
        "Danh sách Core thay đổi. Cần chủ skill duyệt bộ cài mới. Không ghi tệp.",
    )
    require(
        all(
            isinstance(h, str) and re.fullmatch("[a-f0-9]{64}", h) for h in fs.values()
        ),
        "Danh sách SHA-256 không hợp lệ.",
    )
    for key in ("required_config", "required_local_files"):
        arr = doc.get(key, [])
        require(
            isinstance(arr, list)
            and all(
                isinstance(x, str)
                and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", x)
                and x not in (".", "..")
                for x in arr
            ),
            "Khai báo cấu hình không hợp lệ.",
        )
    return doc


def missing(doc, conf):
    result = []
    for key in doc.get("required_config", []):
        x = conf
        for k in key.split("."):
            x = x.get(k) if isinstance(x, dict) else None
        if x is None or x == "":
            result.append(CONFIG + " → " + key)
    for f in doc.get("required_local_files", []):
        if not target(f).is_file():
            result.append(f)
    return result


def validate(n, b):
    require(len(b) <= MAX, "Tệp vượt giới hạn: " + n)
    try:
        s = b.decode("utf-8-sig")
        if n.endswith(".py"):
            compile(s, n, "exec")
        if n.endswith(".json"):
            decode(b)
        if n.endswith(".jsonl"):
            for line in s.splitlines():
                if line.strip():
                    json.loads(line)
        if n == "scripts/updater.py":
            import ast

            tree = ast.parse(s)
            assignments = [
                x.value
                for x in tree.body
                if isinstance(x, ast.Assign)
                and any(getattr(t, "id", None) == "CORE" for t in x.targets)
            ]
            require(
                len(assignments) == 1
                and set(
                    next(
                        t.value
                        for t in ast.walk(assignments[0])
                        if isinstance(t, ast.Constant)
                        and isinstance(t.value, str)
                        and "SKILL.md" in t.value
                    ).split()
                )
                == CORE,
                "Bản mới đổi danh sách Core. Cần chủ skill duyệt bộ cài mới.",
            )
        if n == "SKILL.md":
            require(
                s.startswith("---")
                and "name: skill-dang-video" in s
                and "updater.py" in s,
                "SKILL.md thiếu khai báo hoặc lệnh cập nhật.",
            )
    except (
        ValueError,
        UnicodeError,
        SyntaxError,
        AttributeError,
        IndexError,
        StopIteration,
    ):
        raise Stop("Không đọc được nội dung Core: " + n) from None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Stop(
            "GitHub chuyển hướng. Kiểm tra lại tên kho, không chuyển tiếp token."
        )


class Github:
    def __init__(self, conf):
        repo = conf.get("repository")
        branch = conf.get("branch")
        private = conf.get("private")
        require(
            isinstance(repo, str) and isinstance(branch, str) and type(private) is bool,
            "Điền repository, branch và private trong config.local.json theo config.example.json.",
        )
        repo = repo.removeprefix("https://github.com/").rstrip("/").removesuffix(".git")
        require(
            re.fullmatch(r"[\w-]+/[\w.-]+", repo, re.ASCII)
            and ".." not in repo
            and not repo.endswith("."),
            "Cần kho GitHub dạng CHU/KHO.",
        )
        require(
            re.fullmatch(r"[A-Za-z0-9._/-]+", branch)
            and ".." not in branch
            and all(branch.split("/")),
            "Chưa điền đúng nhánh GitHub.",
        )
        self.prefix = "https://api.github.com/repos/" + repo + "/"
        self.headers = {
            "User-Agent": "skill-dang-video-update",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        self.opener = urllib.request.build_opener(NoRedirect())
        auth = conf.get("auth", "token" if private else "anonymous")
        require(
            auth in (("gh", "token") if private else ("gh", "anonymous")),
            "Chọn auth là gh hoặc token cho kho riêng, gh hoặc anonymous cho kho công khai.",
        )
        self.use_cli = auth == "gh"
        self.endpoint = "repos/" + repo + "/"
        if private and not self.use_cli:
            token = os.getenv("SKILL_GITHUB_TOKEN", "").strip()
            if not token:
                env = (optional(".env") or b"").decode("utf-8-sig")
                token = next(
                    (
                        v.split("=", 1)[1].strip().strip("'\"")
                        for v in env.splitlines()
                        if v.startswith("SKILL_GITHUB_TOKEN=")
                    ),
                    "",
                )
            require(
                re.fullmatch(r"[A-Za-z0-9_.-]+", token),
                "Kho riêng tư cần SKILL_GITHUB_TOKEN chỉ đọc trong .env.",
            )
            self.headers["Authorization"] = "Bearer " + token
        sha = decode(
            self.get("commits/" + urllib.parse.quote(branch, safe=""), False)
        ).get("sha")
        require(
            isinstance(sha, str) and re.fullmatch("[0-9a-f]{40}", sha),
            "GitHub không trả về mã commit hợp lệ.",
        )
        self.commit = sha

    def get(self, url, raw=True):
        accept = (
            "application/vnd.github.raw+json" if raw else "application/vnd.github+json"
        )
        if self.use_cli:
            return self.cli_get(url, accept)
        req = urllib.request.Request(
            self.prefix + url, headers={**self.headers, "Accept": accept}
        )
        try:
            with self.opener.open(req, timeout=25) as response:
                data = response.read(MAX + 1)
        except urllib.error.HTTPError as exc:
            raise Stop(
                f"GitHub trả mã {exc.code}. Kiểm tra kho, nhánh, quyền đọc và hạn mức API."
            ) from None
        except (OSError, http.client.HTTPException):
            raise Stop(
                "Không kết nối được GitHub. Kiểm tra mạng và chứng chỉ HTTPS."
            ) from None
        require(len(data) <= MAX, "Câu trả lời từ GitHub quá lớn.")
        return data

    def cli_get(self, url, accept):
        # GitHub CLI chỉ trả nội dung API. Trình cập nhật không lấy token từ gh.
        path = shutil.which("gh")
        require(path, "Cần cài GitHub CLI và đăng nhập github.com bằng gh auth login.")
        env = dict(
            os.environ,
            GH_PROMPT_DISABLED="1",
            GH_NO_UPDATE_NOTIFIER="1",
            GH_NO_EXTENSION_UPDATE_NOTIFIER="1",
            GH_HOST="github.com",
        )
        env.pop("GH_DEBUG", None)
        try:
            result = subprocess.run(
                [
                    path,
                    "api",
                    "--hostname",
                    "github.com",
                    "--method",
                    "GET",
                    "-H",
                    "Accept: " + accept,
                    "-H",
                    "X-GitHub-Api-Version: 2022-11-28",
                    self.endpoint + url,
                ],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=40,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired):
            raise Stop(
                "Không gọi được GitHub CLI. Kiểm tra gh và kết nối mạng."
            ) from None
        require(
            result.returncode == 0,
            "GitHub CLI không đọc được bản cập nhật. Kiểm tra gh auth status, quyền đọc kho và nhánh.",
        )
        require(len(result.stdout) <= MAX, "Câu trả lời từ GitHub quá lớn.")
        return result.stdout

    def fetch(self, n):
        return self.get("contents/" + urllib.parse.quote(n) + "?ref=" + self.commit)


class Folder:
    """Dùng bộ phát hành tin cậy trên đĩa để nghiệm thu ngoại tuyến."""

    def __init__(self, folder):
        self.base = Path(folder).resolve(strict=True)
        require(self.base != ROOT, "Chọn bộ phát hành khác thư mục đang dùng.")
        self.commit = "local-" + digest(self.fetch(MANIFEST))

    def fetch(self, n):
        return read(n, self.base)


@contextlib.contextmanager
def locked():
    with contextlib.ExitStack() as stack:
        names = [".update.lock"]
        if target("data").is_dir():
            names.extend(
                "data/" + n + ".lock"
                for n in ("queue", "commands", "community_edit", "public_stats")
            )
        for name in names:
            p = target(name)
            if name.startswith("data/") and not p.exists():
                continue
            try:
                f = stack.enter_context(
                    p.open("r+b" if name.startswith("data/") else "a+b")
                )
                f.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise Stop(
                    "Skill đang bận hoặc khóa không khả dụng. Chờ tác vụ kết thúc rồi thử lại."
                ) from None
        yield


def log(row, status):
    line = {**row, "time": now(), "status": status}
    with target(LOG).open("ab") as f:
        f.write((json.dumps(line, ensure_ascii=False) + "\n").encode())
        f.flush()
        os.fsync(f.fileno())


def old_version():
    return decode(optional(VERSION) or b"{}").get("commit") or (
        "local-" + digest(read(MANIFEST))
    )


def record(new="", files=None):
    return dict(
        old_commit=old_version(),
        new_commit=new,
        files=files or [],
        backup="",
        transaction=uuid.uuid4().hex,
    )


def backup(row, old):
    rel = (
        "backups/"
        + dt.datetime.now().strftime("%Y%m%d-%H%M%S-")
        + uuid.uuid4().hex[:12]
        + ".zip"
    )
    p = target(rel)
    p.parent.mkdir(exist_ok=True)
    dest_path = str(p)
    with p.open("xb") as f:
        with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            for n, b in old.items():
                if b is not None:
                    z.writestr(n, b)
        f.flush()
        os.fsync(f.fileno())
    with zipfile.ZipFile(p) as z:
        require(
            all(z.read(n) == b for n, b in old.items() if b is not None),
            "Không xác minh được bản sao lưu.",
        )
    row["backup"] = dest_path
    return rel, digest(p.read_bytes())


def recover():
    job = decode(read(JOURNAL))
    row = job["record"]
    rel = job["archive"]
    require(
        re.fullmatch(r"backups/[0-9]{8}-[0-9]{6}-[a-f0-9]{12}\.zip", rel),
        "Tên bản sao lưu không hợp lệ.",
    )
    p = target(rel)
    require(
        digest(p.read_bytes()) == job["sha256"],
        "Bản sao lưu đã thay đổi. Cần chủ skill kiểm tra.",
    )
    patterns = rules()
    files = row["files"]
    require(
        set(files) <= (CORE | {MANIFEST})
        and not any(protected(n, patterns) for n in files),
        "Không khôi phục vào đường dẫn được bảo vệ.",
    )
    with zipfile.ZipFile(p) as z:
        require(z.testzip() is None, "Không đọc được bản sao lưu.")
        original = {n: z.read(n) for n in files}
        original[VERSION] = z.read(VERSION) if VERSION in z.namelist() else None
    for n, b in original.items():
        current = optional(n)
        require(
            current == b
            or (current is not None and digest(current) == job["after"][n]),
            "Phát hiện thay đổi ngoài giao dịch ở " + n + ". Giữ nguyên để kiểm tra.",
        )
    for n, b in original.items():
        if optional(n) != b:
            if b is None:
                target(n).unlink(missing_ok=True)
            else:
                atomic(n, b)
    require(
        all(optional(n) == b for n, b in original.items()), "Khôi phục chưa hoàn tất."
    )
    log(row, "Đã khôi phục")
    target(JOURNAL).unlink()
    print("Đã khôi phục Core và phiên bản trước. Kiểm tra lại trước khi cập nhật tiếp.")


def commit(row, old, patch):
    rel, checksum = backup(row, old)
    print("Đã sao lưu và đối chiếu:", row["backup"])
    after = {**patch, VERSION: encode(dict(commit=row["new_commit"], updated_at=now()))}
    log(row, "Bắt đầu")
    if not all(optional(n) == v for n, v in old.items()):
        log(row, "Đã dừng do thay đổi đồng thời")
        raise Stop("Core vừa thay đổi. Hủy ghi.")
    job = dict(
        record=row,
        archive=rel,
        sha256=checksum,
        after={k: digest(b) for k, b in after.items()},
    )
    atomic(JOURNAL, encode(job))
    try:
        for n, b in after.items():
            require(optional(n) == old[n], "Có thao tác ghi đồng thời ở " + n)
            atomic(n, b)
        require(
            all(read(n) == after.get(n, b) for n, b in old.items()),
            "Kết quả ghi khác kế hoạch.",
        )
        for n, b in patch.items():
            validate(n, read(n))
        log(row, "Thành công")
        target(JOURNAL).unlink()
    except BaseException:
        try:
            recover()
        except BaseException:
            raise Stop(
                "Chưa khôi phục xong. Giữ nguyên bản sao lưu và chạy update --recover."
            ) from None
        raise Stop("Đã hủy bản cập nhật lỗi.") from None
    print("Cập nhật thành công. Mã phiên bản:", row["new_commit"])


def plan(source, conf, dry, row):
    row["new_commit"] = source.commit
    local = read(MANIFEST)
    base = check_manifest(local)
    remote = source.fetch(MANIFEST)
    doc = check_manifest(remote)
    opts = rules()
    absent = missing(doc, conf)
    before = {n: read(n) for n in sorted(CORE)}
    before[MANIFEST] = local
    before[VERSION] = optional(VERSION)
    changed = []
    conflicts = []
    keep = []
    for n in sorted(CORE):
        h = digest(before[n])
        if doc["files"][n] == h:
            keep.append(n)
            continue
        if protected(n, opts) or h != base["files"][n]:
            conflicts.append(n)
        else:
            changed.append(n)
    if local != remote:
        if protected(MANIFEST, opts):
            conflicts.append(MANIFEST)
        else:
            changed.append(MANIFEST)
    row["files"] = changed
    print("Phiên bản hiện tại:", row["old_commit"], "→", source.commit)
    print("Sẽ thay đổi nếu đủ điều kiện:", ", ".join(changed) or "Không có")
    print("Giữ nguyên Core:", ", ".join(keep) or "Không có")
    print("Bảo toàn Local và mọi đường dẫn ngoài Core:", ", ".join(opts))
    if changed or source.commit != row["old_commit"]:
        print(
            "Khi chạy thật, trình cập nhật ghi bản sao lưu, nối nhật ký và lưu mã phiên bản trong",
            VERSION,
        )
    if absent:
        print("Cần bổ sung thủ công:", ", ".join(absent))
    if conflicts:
        print(
            "Giữ nguyên vì đang được bảo vệ hoặc đã sửa tại máy:", ", ".join(conflicts)
        )
    require(
        not absent and not conflicts,
        "Tạm dừng. Vui lòng xử lý các mục trên trước khi cập nhật.",
    )
    if not changed and source.commit == row["old_commit"]:
        print("Đã ở phiên bản mới nhất.")
        if not dry:
            log(row, "Đã mới nhất")
        return
    patch = {}
    for n in changed:
        b = remote if n == MANIFEST else source.fetch(n)
        if n != MANIFEST:
            require(digest(b) == doc["files"][n], "Sai SHA-256 ở " + n)
        validate(n, b)
        patch[n] = b
    if dry:
        print("Chỉ xem trước. Không ghi tệp, nhật ký hay bản sao lưu.")
        return
    require(
        opts == rules()
        and conf == decode(optional(CONFIG) or b"{}")
        and not missing(doc, conf),
        "Cấu hình vừa thay đổi. Chạy lại để kiểm tra.",
    )
    commit(row, before, patch)


def export(folder):
    # Tạo thư mục phát hành mới, tuyệt đối không sao chép dữ liệu máy.
    dest = Path(folder).resolve()
    require(
        not dest.exists() and not dest.is_relative_to(ROOT),
        "Hãy chọn một thư mục mới ngoài skill.",
    )
    doc = check_manifest(read(MANIFEST))
    opts = rules()
    release = {}
    for n in sorted(CORE):
        require(not protected(n, opts), "Đã bảo vệ tệp Core: " + n)
        b = read(n)
        validate(n, b)
        require(
            not re.search(
                rb"UC[A-Za-z0-9_-]{22}\b|LAC_\d\d|gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}",
                b,
            ),
            "Có dấu hiệu dữ liệu riêng trong " + n,
        )
        release[n] = b
    doc["files"] = {n: digest(b) for n, b in release.items()}
    release[MANIFEST] = encode(doc)
    dest.mkdir(parents=True)
    for n, b in release.items():
        p = dest / n
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("xb") as f:
            f.write(b)
    print("Đã xuất Core và manifest vào", dest)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Stop(
            "Lệnh chưa đúng. Dùng update, update --dry-run, update --recover hoặc export THƯ_MỤC_MỚI."
        )


def main(argv=None):
    row = None
    try:
        parser = Parser(add_help=False, allow_abbrev=False)
        parser.add_argument("action", choices=["update", "export"])
        parser.add_argument("output", nargs="?")
        parser.add_argument("--source-dir")
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--recover", action="store_true")
        a = parser.parse_args(argv)
        if a.action == "export":
            require(
                a.output and not (a.dry_run or a.recover or a.source_dir),
                "Dùng export THƯ_MỤC_MỚI.",
            )
            require(
                not target(JOURNAL).exists(),
                "Hãy khôi phục giao dịch trước khi xuất Core.",
            )
            export(a.output)
            return 0
        require(
            not a.output and not (a.recover and (a.source_dir or a.dry_run)),
            "Kiểm tra lại tùy chọn lệnh update.",
        )
        with contextlib.nullcontext() if a.dry_run else locked():
            if target(JOURNAL).exists():
                require(
                    not a.dry_run, "Còn giao dịch dang dở. Dùng update --recover trước."
                )
                recover()
                return 0
            if a.recover:
                print("Không có giao dịch dang dở.")
                return 0
            row = record()
            try:
                conf = decode(optional(CONFIG) or b"{}")
                source = Folder(a.source_dir) if a.source_dir else Github(conf)
                plan(source, conf, a.dry_run, row)
            except Exception:
                if not a.dry_run and not row["backup"]:
                    log(row, "Đã dừng trước khi ghi")
                raise
        return 0
    except Stop as e:
        print("Thông báo:", e)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        zipfile.BadZipFile,
        RuntimeError,
        EOFError,
        AttributeError,
    ):
        print(
            "Không thể hoàn tất. Kiểm tra tệp, quyền ghi, dung lượng và cấu hình. Nếu giao dịch dang dở, dùng update --recover."
        )
    return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
