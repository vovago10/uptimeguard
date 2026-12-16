import subprocess, sys
from ug_api import req, login

URL = "http://host.docker.internal:8090/api/status"
T = login()
servers = req("/servers", token=T)
srv = next((s for s in servers if s["name"] == "Ubuntu-WSL Nginx"), None)
test = req("/servers/test", {"url": URL}, token=T, method="POST")
print("Перевірка підключення:", {k: test.get(k) for k in ("ok", "statusCode", "latencyMs", "serverHeader", "error")})
if srv is None:
    conn = req("/servers", {"name": "Ubuntu-WSL Nginx", "url": URL, "type": "Nginx", "checkInterval": 30,
                            "environment": "stage", "tags": ["lab"]}, token=T, method="POST")
else:
    conn = req(f"/servers/{srv['id']}/connection", token=T)
sid = conn["serverId"]
cfg = {"maxLatency": 500, "maxErrorRate": 5, "slaTarget": 99.5, "checkInterval": 30, "telegram": True, "email": False,
       "expectedCodes": "200-399", "keyword": None, "timeout": 10, "retriesBeforeDown": 2, "maxCpu": 80, "maxRam": 90,
       "anomalyDetection": True, "anomalySensitivity": 3.0}
try:
    req(f"/servers/{sid}/config", cfg, token=T, method="PUT")
except Exception as e:
    print("config error:", getattr(e, "read", lambda: b"")().decode("utf-8", "replace")); raise
env = f"UG_API=http://localhost:8088\nUG_SERVER_ID={sid}\nUG_KEY={conn['apiKey']}\n"
subprocess.run(["wsl.exe", "-d", "Ubuntu", "-u", "root", "--", "bash", "-c",
                "umask 077; cat > /etc/uptimeguard-agent.env"], input=env.encode(), check=True)
print("Сервер:", sid, "| пороги: latency 500 мс, помилки 5 %, CPU 80 %, SLA 99,5 %, перевірка кожні 30 с")
