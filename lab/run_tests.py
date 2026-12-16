import json
import subprocess
import sys
import time
from datetime import datetime

from ug_api import login, req

import os
SID = os.environ.get("UG_SID", "SRV-85183B")
ONLY = sys.argv[1].split(",") if len(sys.argv) > 1 else ["down", "latency", "5xx", "cpu", "agent"]
OUT = sys.argv[2] if len(sys.argv) > 2 else "results.json"
TOKEN = login()
RESULTS = []


def wsl(cmd: str, background: bool = False):
    args = ["wsl.exe", "-d", "Ubuntu", "-u", "root", "--", "bash", "-c", cmd]
    if background:
        return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")


def server():
    return next(s for s in req("/servers", token=TOKEN) if s["id"] == SID)


def alerts_after(last_id: int):
    return [a for a in req("/alerts?limit=200", token=TOKEN) if a["serverId"] == SID and a["id"] > last_id]


def last_alert_id():
    ids = [a["id"] for a in req("/alerts?limit=200", token=TOKEN)]
    return max(ids, default=0)


def incidents():
    return req(f"/incidents?server_id={SID}", token=TOKEN)


def wait(pred, timeout_s, step=10):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        v = pred()
        if v:
            return v, round(time.time() - t0)
        time.sleep(step)
    return None, round(time.time() - t0)


def log(*a):
    print(datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def record(name, expected, got, ok, details=None):
    RESULTS.append({"test": name, "expected": expected, "got": got, "ok": bool(ok), "details": details or [],
                    "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
    log(("✓" if ok else "✗"), name, "—", got)


def settle(seconds=90):
    log(f"пауза {seconds} с")
    time.sleep(seconds)


def t_down():
    before = last_alert_id()
    inc_before = len(incidents())
    log("T1: зупиняю nginx")
    wsl("systemctl stop nginx")
    st, t_down_s = wait(lambda: server()["status"] == "down", 240)
    crit, _ = wait(lambda: [a for a in alerts_after(before) if a["severity"] == "CRITICAL"], 60)
    time.sleep(60)
    log("T1: запускаю nginx")
    wsl("systemctl start nginx")
    up, t_up_s = wait(lambda: server()["status"] in ("up", "warning"), 180)
    time.sleep(5)
    inc = incidents()
    closed = len(inc) > inc_before and inc[0]["end"] is not None
    new = alerts_after(before)
    record("Відмова сервера → інцидент і сповіщення",
           "статус Down, CRITICAL-сповіщення, інцидент відкрито і закрито після відновлення, сповіщення «знову доступний»",
           f"Down через {t_down_s} с, Up через {t_up_s} с після запуску; інцидент: {inc[0]['start']} – {inc[0]['end']} ({inc[0]['duration']})"
           if inc else "інцидент не знайдено",
           st and crit and up and closed and any("знову доступний" in a["message"] for a in new),
           [f"{a['time']} {a['severity']}: {a['message']} [{a['channel']}: {a['status']}]" for a in new])


def t_latency():
    before = last_alert_id()
    log("T2: вмикаю деградацію /api (0,7–1,2 с) на 4 хв")
    wsl("mkdir -p /run/uglab; touch /run/uglab/degraded")
    is_anom = lambda a: a["message"].startswith("Аномалія") and "latency" in a["message"]
    is_thr = lambda a: "перевищує поріг" in a["message"] and "latency" in a["message"]
    both, _ = wait(lambda: [1] if any(map(is_anom, alerts_after(before))) and any(map(is_thr, alerts_after(before))) else [], 240)
    new = alerts_after(before)
    got = [a for a in new if is_anom(a)]
    wsl("rm -f /run/uglab/degraded")
    thr = [a for a in new if is_thr(a)]
    record("Сплеск latency → аномалія",
           "сповіщення «Аномалія: … latency» (z-оцінка ≥ 3) і WARNING про перевищення порогу 500 мс",
           (f"аномалія о {got[0]['time']}; " if got else "аномалію не виявлено; ") + (f"WARNING поріг 500 мс о {thr[0]['time']}" if thr else "порогового WARNING немає"),
           bool(got) and bool(thr), [f"{a['time']} {a['severity']}: {a['message']} [{a['channel']}: {a['status']}]" for a in new])


def t_5xx():
    before = last_alert_id()
    log("T3: 90 с запитів /error (~8 rps) понад фоновий трафік")
    wsl("timeout 90 bash -c 'while true; do for i in 1 2 3 4 5 6 7 8; do "
        "curl -s -o /dev/null http://127.0.0.1:8090/error & done; sleep 1; done'; sleep 1")
    got, t_s = wait(lambda: [a for a in alerts_after(before) if "error rate" in a["message"]], 120)
    new = alerts_after(before)
    record("5xx понад поріг → сповіщення",
           "WARNING «error rate … перевищує поріг 5 %» від агента (access-лог)",
           f"сповіщення отримано (ще {t_s} с після сплеску): {got[-1]['message']}" if got else "сповіщення немає",
           bool(got), [f"{a['time']} {a['severity']}: {a['message']} [{a['channel']}: {a['status']}]" for a in new])


def t_cpu():
    before = last_alert_id()
    log("T4: навантаження CPU на всіх ядрах 170 с")
    wsl("python3 - <<'EOF'\nimport multiprocessing as m, os, time\n"
        "def b():\n    e=time.time()+170\n    while time.time()<e: pass\n"
        "ps=[m.Process(target=b) for _ in range(os.cpu_count())]\n[p.start() for p in ps]\n[p.join() for p in ps]\nEOF")
    got, t_s = wait(lambda: [a for a in alerts_after(before) if "CPU" in a["message"] and "вище порогу" in a["message"]], 90)
    new = alerts_after(before)
    record("CPU понад поріг → WARNING",
           "WARNING (або CRITICAL від 95 %) «CPU … вище порогу 80 % (2 вимір. поспіль)» за heartbeat агента",
           f"{got[-1]['severity']}: {got[-1]['message']}" if got else "сповіщення немає",
           bool(got), [f"{a['time']} {a['severity']}: {a['message']} [{a['channel']}: {a['status']}]" for a in new])


def t_agent_off():
    log("T5: зупиняю агент")
    wsl("systemctl stop uptimeguard-agent")
    off, t_off = wait(lambda: server()["agentStatus"] == "offline", 300, step=15)
    log("T5: запускаю агент")
    wsl("systemctl start uptimeguard-agent")
    on, t_on = wait(lambda: server()["agentStatus"] == "online", 120, step=5)
    record("Агент вимкнено → «офлайн»",
           "agentStatus = offline приблизно через 3 хв без даних, online одразу після запуску",
           f"offline через {t_off} с, online через {t_on} с після запуску", off and on)


if __name__ == "__main__":
    wsl("mkdir -p /run/uglab; touch /run/uglab/no-events; rm -f /run/uglab/degraded")
    log("Сервер:", SID, "| статус:", server()["status"], "| агент:", server()["agentStatus"])
    tests = {"down": t_down, "latency": t_latency, "5xx": t_5xx, "cpu": t_cpu, "agent": t_agent_off}
    for i, test in enumerate(tests[n] for n in ONLY):
        if i:
            settle()
        try:
            test()
        except Exception as e:
            record(test.__name__, "—", f"помилка тесту: {e!r}", False)
    wsl("rm -f /run/uglab/no-events")
    json.dump(RESULTS, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    log("Готово:", sum(r["ok"] for r in RESULTS), "/", len(RESULTS))
