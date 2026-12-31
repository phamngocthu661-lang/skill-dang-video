"""Inspect browser processes and local GPM port settings."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Sequence, Set

IS_WINDOWS = os.name == "nt"

BROWSER_EXE_NAMES: Set[str] = {
    "chrome.exe",
    "firefox.exe",
    "msedge.exe",
    "brave.exe",
    "opera.exe",
}

TH32CS_SNAPPROCESS = 0x00000002
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SYNCHRONIZE = 0x00100000
PROCESS_COMMAND_LINE_INFORMATION = 60

WM_CLOSE = 0x0010
SW_RESTORE = 9
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010

_CMD_PORT_RE = re.compile(r"--remote-debugging-port=(\d+)")
_CMD_UDATA_RE = re.compile(r'--user-data-dir=(?:"([^"]+)"|([^\s]+))')


if IS_WINDOWS:

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", ctypes.wintypes.DWORD),
            ("cntUsage", ctypes.wintypes.DWORD),
            ("th32ProcessID", ctypes.wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", ctypes.wintypes.DWORD),
            ("cntThreads", ctypes.wintypes.DWORD),
            ("th32ParentProcessID", ctypes.wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", ctypes.wintypes.DWORD),
            ("szExeFile", ctypes.c_wchar * 260),
        ]

    class UNICODE_STRING(ctypes.Structure):
        _fields_ = [
            ("Length", ctypes.wintypes.USHORT),
            ("MaximumLength", ctypes.wintypes.USHORT),
            ("Buffer", ctypes.c_wchar_p),
        ]

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _ntdll = ctypes.WinDLL("ntdll", use_last_error=True)
    _user32 = ctypes.WinDLL("user32", use_last_error=True)

    _kernel32.CreateToolhelp32Snapshot.argtypes = [
        ctypes.wintypes.DWORD,
        ctypes.wintypes.DWORD,
    ]
    _kernel32.CreateToolhelp32Snapshot.restype = ctypes.wintypes.HANDLE
    _kernel32.Process32FirstW.argtypes = [
        ctypes.wintypes.HANDLE,
        ctypes.POINTER(PROCESSENTRY32W),
    ]
    _kernel32.Process32FirstW.restype = ctypes.wintypes.BOOL
    _kernel32.Process32NextW.argtypes = [
        ctypes.wintypes.HANDLE,
        ctypes.POINTER(PROCESSENTRY32W),
    ]
    _kernel32.Process32NextW.restype = ctypes.wintypes.BOOL
    _kernel32.OpenProcess.argtypes = [
        ctypes.wintypes.DWORD,
        ctypes.wintypes.BOOL,
        ctypes.wintypes.DWORD,
    ]
    _kernel32.OpenProcess.restype = ctypes.wintypes.HANDLE
    _kernel32.TerminateProcess.argtypes = [
        ctypes.wintypes.HANDLE,
        ctypes.wintypes.UINT,
    ]
    _kernel32.TerminateProcess.restype = ctypes.wintypes.BOOL
    _kernel32.WaitForSingleObject.argtypes = [
        ctypes.wintypes.HANDLE,
        ctypes.wintypes.DWORD,
    ]
    _kernel32.WaitForSingleObject.restype = ctypes.wintypes.DWORD
    _kernel32.CloseHandle.argtypes = [ctypes.wintypes.HANDLE]
    _kernel32.CloseHandle.restype = ctypes.wintypes.BOOL
    _ntdll.NtQueryInformationProcess.argtypes = [
        ctypes.wintypes.HANDLE,
        ctypes.c_ulong,
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong),
    ]
    _ntdll.NtQueryInformationProcess.restype = ctypes.c_long


def is_local_port_open_fast(port: int, timeout: float = 0.05) -> bool:
    """Kiểm tra cổng TCP loopback `127.0.0.1` cực nhanh."""
    if port <= 0:
        return False
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def _query_cmdline_buffer(h_proc: Any, buf_size: int) -> tuple[int, Any, int]:
    ret_len = ctypes.c_ulong(0)
    buf = ctypes.create_string_buffer(buf_size)
    status = _ntdll.NtQueryInformationProcess(
        h_proc,
        PROCESS_COMMAND_LINE_INFORMATION,
        buf,
        buf_size,
        ctypes.byref(ret_len),
    )
    return int(status), buf, int(ret_len.value)


def _get_process_cmdline_win32(pid: int) -> str:
    """Đọc CommandLine của tiến trình trực tiếp qua `NtQueryInformationProcess(60)`."""
    if not IS_WINDOWS or pid <= 4:
        return ""
    h_proc = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not h_proc:
        return ""
    try:
        status, buf, req_len = _query_cmdline_buffer(h_proc, 8192)
        if status & 0xffffffff == 0xC0000004 and req_len > 8192:
            status, buf, _ = _query_cmdline_buffer(h_proc, req_len + 256)
        if status != 0:
            return ""
        ustr = UNICODE_STRING.from_buffer(buf)
        if not ustr.Length or not ustr.Buffer:
            return ""
        return ustr.Buffer[: ustr.Length // ctypes.sizeof(ctypes.c_wchar)]
    except Exception:
        return ""
    finally:
        _kernel32.CloseHandle(h_proc)


def _snapshot_matching_pids(
    match_fn: Any,
) -> List[int]:
    if not IS_WINDOWS:
        return []
    h_snap = _kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if h_snap == ctypes.wintypes.HANDLE(-1).value:
        return []
    matched: List[int] = []
    try:
        pe = PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if _kernel32.Process32FirstW(h_snap, ctypes.byref(pe)):
            while True:
                if match_fn(pe.szExeFile.lower()):
                    matched.append(int(pe.th32ProcessID))
                if not _kernel32.Process32NextW(h_snap, ctypes.byref(pe)):
                    break
    finally:
        _kernel32.CloseHandle(h_snap)
    return matched


def is_gpm_app_process_running() -> bool:
    """Kiểm tra nhanh tiến trình `GPMLoginGlobal.exe` có đang chạy hay không."""
    return bool(_snapshot_matching_pids(lambda name: "gpmlogin" in name))


def _record_browser_pid(found: Dict[str, Dict[str, Any]], pid: int, cmd: str) -> None:
    um = _CMD_UDATA_RE.search(cmd)
    if not um:
        return
    udir = (um.group(1) or um.group(2) or "").rstrip("\\/")
    cand_id = os.path.basename(udir) if udir else ""
    if not cand_id:
        return

    entry = found.setdefault(
        cand_id,
        {"cdp_port": 0, "root_pid": 0, "pids": [], "user_data_dir": udir},
    )
    entry["pids"].append(pid)
    pm = _CMD_PORT_RE.search(cmd)
    if "--type=" not in cmd:
        entry["root_pid"] = pid
        if pm:
            entry["cdp_port"] = int(pm.group(1))
    elif not entry["cdp_port"] and pm:
        entry["cdp_port"] = int(pm.group(1))


def _verify_found_ports(found: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    items = [(cid, info) for cid, info in found.items() if info["cdp_port"] > 0]
    if not items:
        return {}
    if len(items) <= 2:
        return {
            cid: info
            for cid, info in items
            if is_local_port_open_fast(info["cdp_port"], timeout=0.05)
        }
    verified: Dict[str, Dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=min(8, len(items))) as pool:
        futs = {
            cid: pool.submit(is_local_port_open_fast, info["cdp_port"], 0.05)
            for cid, info in items
        }
        for cid, info in items:
            try:
                if futs[cid].result(timeout=0.3):
                    verified[cid] = info
            except Exception:
                pass
    return verified


def scan_gpm_browser_processes(verify_ports: bool = True) -> Dict[str, Dict[str, Any]]:
    """Quét toàn bộ tiến trình trình duyệt GPM đang chạy trên máy trong ~2–15ms."""
    browser_pids = _snapshot_matching_pids(lambda name: name in BROWSER_EXE_NAMES)
    if not browser_pids:
        return {}

    found: Dict[str, Dict[str, Any]] = {}
    for pid in browser_pids:
        cmd = _get_process_cmdline_win32(pid)
        if cmd:
            _record_browser_pid(found, pid, cmd)

    if not verify_ports:
        return {
            k: v for k, v in found.items() if v["cdp_port"] > 0 or v["root_pid"] > 0
        }
    return _verify_found_ports(found)


import re, os


APPDATA_DIR = os.path.join(os.environ.get("APPDATA", ""), "GPMLoginGlobal")
LOCALAPPDATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", ""), "GPMLoginGlobal")
SETTING_FILE_PATHS = [
    os.path.join(APPDATA_DIR, "setting.dat"),
    os.path.join(LOCALAPPDATA_DIR, "setting.dat"),
    os.path.join(os.environ.get("APPDATA", ""), "GPMLogin", "setting.dat"),
]
HTTP_PORT_FILE_PATHS = [
    os.path.join(APPDATA_DIR, "http.port"),
    os.path.join(LOCALAPPDATA_DIR, "http.port"),
    r"D:\GPMLoginGlobal\http.port",
    r"C:\GPMLoginGlobal\http.port",
    r"E:\GPMLoginGlobal\http.port",
]

DEFAULT_PORTS = [9495, 19996, 19995]


def extract_cdp_port_from_start_data(d: Dict[str, Any]) -> int:
    cdp_p = int(d.get("remote_debugging_port") or 0)
    if cdp_p:
        return cdp_p
    for field_k, pat in (
        ("remote_debugging_address", r":(\d+)$"),
        ("websocket_debugging_url", r":(\d+)/"),
    ):
        m = re.search(pat, str(d.get(field_k) or ""))
        if m:
            return int(m.group(1))
    return 0


def _natural_sort_key(text: str) -> List[Any]:
    return [
        int(tok) if tok.isdigit() else tok.lower()
        for tok in re.split(r"(\d+)", str(text or ""))
    ]


def sort_profiles_stable(profiles: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Sắp xếp danh sách Profile ổn định theo `seq_no` cố định tăng dần (P01, P02...)."""
    return sorted(
        profiles,
        key=lambda p: (
            int(p.get("seq_no") or 999999),
            str(p.get("created_at") or ""),
            _natural_sort_key(str(p.get("name") or "")),
        ),
    )
