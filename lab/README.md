# Лабораторія: справжній веб-сервер для UptimeGuard (WSL Ubuntu)

Щоб у UptimeGuard були не демо-, а справжні дані, у WSL Ubuntu (диск D:) піднято невеликий сайт на **nginx**,
який підключено до Docker-версії UptimeGuard як сервер **«Ubuntu-WSL Nginx»** (тег `lab`, середовище `stage`).

| Що | Де | Призначення |
|---|---|---|
| Сайт TechShop Lab | nginx `:8090`, `/var/www/uglab` (джерело — `site/`) | 4 сторінки + статика; access-лог combined + `$request_time` у `/var/log/nginx/uglab_access.log` |
| Бекенд сайту | `uglab-app.service`, `app.py`, `127.0.0.1:9000` за nginx | `/api/status`, `/api/products`, `/api/search`, `POST /api/order`, `/slow?ms=` (затримка), `/error` (500), інше — 404 |
| Агент | `uptimeguard-agent.service` (`agent/uptimeguard_agent.py`) | рядки access-логу кожні 10 с, heartbeat з CPU/RAM щохвилини → `http://localhost:8088` |
| Генератор трафіку | `uglab-traffic.service`, `traffic.py` | фон 1–5 rps з різних IP (127.x.y.z) і User-Agent, ~2 % 404, ~0,5 % 500; події: простій nginx 2–3 хв кожні ~30 хв, деградація /api 3 хв кожні ~45 хв, навантаження CPU 2,5 хв кожні ~60 хв |
| Керовані тести | `run_tests.py` (Windows) | Down → інцидент; latency → аномалія; 5xx → сповіщення; CPU → WARNING; агент вимкнено → «офлайн» |

Health-check UptimeGuard ходить на `http://host.docker.internal:8090/api/status` кожні 30 с.
Пороги сервера: latency 500 мс, помилки 5 %, CPU 80 %, RAM 90 %, SLA 99,5 %, 2 невдачі поспіль до Down.

## Запуск і зупинка

```powershell
powershell -ExecutionPolicy Bypass -File D:\webserver\lab\start-lab.ps1
powershell -ExecutionPolicy Bypass -File D:\webserver\lab\stop-lab.ps1
```

WSL вимикає дистрибутив, коли до нього ніхто не під'єднаний, тому `start-lab.ps1` запускає прихований процес
`uglab-keepalive`. Після перезавантаження ПК лабораторію треба запустити ще раз (Docker Desktop має бути запущений).
Після `stop-lab.ps1` сервер у UptimeGuard стане **Down** — це чесно враховується в простої.

Пауза подій без зупинки трафіку: `wsl -d Ubuntu -u root -- touch /run/uglab/no-events` (повернути — `rm`).
Журнал подій генератора: `wsl -d Ubuntu -u root -- journalctl -u uglab-traffic -f`.

## Встановлення з нуля

```powershell
wsl -d Ubuntu -u root -- bash /mnt/d/webserver/lab/install.sh   # nginx-сайт, бекенд, systemd-служби
python D:\webserver\lab\register.py                              # сервер у UptimeGuard + /etc/uptimeguard-agent.env
powershell -ExecutionPolicy Bypass -File D:\webserver\lab\start-lab.ps1
```

`register.py` бере пароль DevOps з `D:\webserver\.demo-credentials.txt`; API-ключ агента записується лише у WSL
(`/etc/uptimeguard-agent.env`, права 600) і на екран не виводиться.

Логи nginx ротуються logrotate (зберігається 7 файлів), тож диск не заповнюється.


> 14.12.2026: агент лабораторії перевстановлено однією командою (`/api/agent/install.sh`). Служба та сама — `uptimeguard-agent`, конфіг `/etc/uptimeguard/agent.env`, лог `/var/log/nginx/uptimeguard_access.log`. Старі `/etc/uptimeguard-agent.env` і `/opt/uglab/uptimeguard_agent.py` більше не використовуються; копія попередніх конфігів — `/root/uglab-backup-20261214-*`.
