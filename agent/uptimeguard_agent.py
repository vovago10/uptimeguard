#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ctypes
import glob
import json
import os
import sys
import time
import urllib.error
import urllib.request

BATCH_LIMIT = 2000

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except AttributeError:
        pass


def newest_file(pattern: str) -> str | None:
    files = glob.glob(pattern)
    return max(files, key=os.path.getmtime) if files else None


def load_state(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(path: str, state: dict) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f)


def send(api: str, server_id: str, key: str, lines: list[str]) -> bool:
    url = f"{api.rstrip('/')}/api/servers/{server_id}/logs"
    req = urllib.request.Request(url, data="\n".join(lines).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "text/plain; charset=utf-8", "X-API-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            body = json.loads(r.read() or b"{}")
            print(f"[{time.strftime('%H:%M:%S')}] надіслано {body.get('parsedLines', len(lines))} рядків, "
                  f"пропущено {body.get('skippedLines', 0)}, сповіщень {body.get('alertsCreated', 0)}")
            return True
    except urllib.error.HTTPError as e:
        print(f"[{time.strftime('%H:%M:%S')}] помилка {e.code}: {e.read().decode('utf-8', 'replace')[:200]}")
        return e.code == 422
    except (urllib.error.URLError, OSError) as e:
        print(f"[{time.strftime('%H:%M:%S')}] UptimeGuard недоступний ({e}); повторю пізніше")
        return False


HEARTBEAT_S = 60


def _cpu_times() -> tuple[int, int] | None:
    if sys.platform.startswith("linux"):
        with open("/proc/stat", encoding="ascii") as f:
            v = [int(x) for x in f.readline().split()[1:]]
        idle = v[3] + (v[4] if len(v) > 4 else 0)
        return idle, sum(v[:8])
    if sys.platform == "win32":
        ft = [ctypes.c_ulonglong() for _ in range(3)]
        if ctypes.windll.kernel32.GetSystemTimes(*[ctypes.byref(x) for x in ft]):
            idle, kernel, user = (x.value for x in ft)
            return idle, kernel + user
    return None


_prev_cpu: tuple[int, int] | None = None


def cpu_percent() -> float | None:
    global _prev_cpu
    try:
        if _prev_cpu is None:
            _prev_cpu = _cpu_times()
            time.sleep(0.5)
        cur = _cpu_times()
    except (OSError, ValueError, AttributeError):
        return None
    if cur is None or _prev_cpu is None:
        return None
    d_idle, d_total = cur[0] - _prev_cpu[0], cur[1] - _prev_cpu[1]
    _prev_cpu = cur
    return round(max(0.0, min(100.0, (1 - d_idle / d_total) * 100)), 1) if d_total > 0 else None


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def ram_percent() -> float | None:
    try:
        if sys.platform.startswith("linux"):
            info = {}
            with open("/proc/meminfo", encoding="ascii") as f:
                for line in f:
                    k, v = line.split(":", 1)
                    info[k] = int(v.split()[0])
            avail = info.get("MemAvailable", info.get("MemFree", 0))
            return round((1 - avail / info["MemTotal"]) * 100, 1)
        if sys.platform == "win32":
            m = _MemoryStatus()
            m.dwLength = ctypes.sizeof(m)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                return round((1 - m.ullAvailPhys / m.ullTotalPhys) * 100, 1)
    except (OSError, ValueError, KeyError, ZeroDivisionError, AttributeError):
        pass
    return None


def heartbeat(api: str, server_id: str, key: str, system: bool = True) -> None:
    stats = {"cpuPercent": cpu_percent(), "ramPercent": ram_percent()} if system else {}
    body = json.dumps(stats).encode() if any(v is not None for v in stats.values()) else b""
    headers = {"X-API-Key": key}
    if body:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"{api.rstrip('/')}/api/servers/{server_id}/heartbeat", data=body, method="POST",
                                 headers=headers)
    try:
        urllib.request.urlopen(req, timeout=10).close()
        if body:
            print(f"[{time.strftime('%H:%M:%S')}] heartbeat: CPU {stats['cpuPercent']} %, RAM {stats['ramPercent']} %")
    except urllib.error.HTTPError as e:
        print(f"[{time.strftime('%H:%M:%S')}] heartbeat: помилка {e.code} {e.read().decode('utf-8', 'replace')[:200]}")
    except (urllib.error.URLError, OSError) as e:
        print(f"[{time.strftime('%H:%M:%S')}] heartbeat не надіслано ({e})")


def main() -> None:
    ap = argparse.ArgumentParser(description="UptimeGuard log agent")
    ap.add_argument("--api", required=True, help="адреса бекенду UptimeGuard, напр. http://192.168.1.10:8000")
    ap.add_argument("--server-id", required=True)
    ap.add_argument("--key", required=True, help="API-ключ сервера з вікна «Інфо»")
    ap.add_argument("--log", required=True, help="шлях до access.log або шаблон (u_ex*.log)")
    ap.add_argument("--interval", type=float, default=10, help="як часто перевіряти нові рядки, с")
    ap.add_argument("--from-start", action="store_true", help="надіслати весь наявний файл, а не лише нові рядки")
    ap.add_argument("--once", action="store_true", help="один прохід і вихід (для cron / Task Scheduler)")
    ap.add_argument("--no-system", action="store_true", help="не надсилати CPU і RAM (лише heartbeat)")
    args = ap.parse_args()

    state_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), f".agent_state_{args.server_id}.json")
    state = load_state(state_path)
    print(f"UptimeGuard agent: {args.log} -> {args.api} ({args.server_id}), інтервал {args.interval} с. Ctrl+C — зупинка.")

    last_heartbeat = None
    while True:
        path = newest_file(args.log)
        if path is None:
            print(f"Файл логу не знайдено: {args.log}")
        else:
            size = os.path.getsize(path)
            if state.get("file") != path:
                state = {"file": path, "offset": 0 if (args.from_start or state.get("file")) else size, "fields": state.get("fields")}
            if size < state["offset"]:
                state["offset"] = 0
            if size > state["offset"]:
                with open(path, "rb") as f:
                    f.seek(state["offset"])
                    chunk = f.read()
                end = chunk.rfind(b"\n") + 1
                if end:
                    lines = chunk[:end].decode("utf-8", "replace").splitlines()
                    for ln in lines:
                        if ln.startswith("#Fields:"):
                            state["fields"] = ln
                    data = [ln for ln in lines if ln.strip() and not ln.startswith("#")]
                    ok = True
                    for i in range(0, len(data), BATCH_LIMIT):
                        batch = data[i:i + BATCH_LIMIT]
                        if state.get("fields"):
                            batch = [state["fields"]] + batch
                        ok = send(args.api, args.server_id, args.key, batch) and ok
                        if not ok:
                            break
                    if ok:
                        state["offset"] += end
                        save_state(state_path, state)
        if last_heartbeat is None or time.monotonic() - last_heartbeat >= HEARTBEAT_S:
            heartbeat(args.api, args.server_id, args.key, system=not args.no_system)
            last_heartbeat = time.monotonic()
        if args.once:
            break
        try:
            time.sleep(args.interval)
        except KeyboardInterrupt:
            break


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
