# UptimeGuard agent

Агент читає access-лог веб-сервера і надсилає **нові** рядки в UptimeGuard
(`POST /api/servers/{id}/logs` з заголовком `X-API-Key`). Ідентифікатор сервера й ключ —
у вікні **«Інфо» (ⓘ)** біля сервера на дашборді.

| Файл | Де працює | Що потрібно |
|---|---|---|
| `uptimeguard_agent.py` | Linux (Nginx, Apache), Windows | Python 3.8+, без пакетів |
| `uptimeguard_agent.ps1` | Windows (IIS) | PowerShell 5.1+ |


## Встановлення однією командою

Майстер «Додати сервер» (крок 3) і вікно «ⓘ» показують готовий рядок з ID сервера, ключем і адресою UptimeGuard.
Скрипти віддає бекенд без входу: `GET /api/agent/install.sh`, `install.ps1`, `uptimeguard_agent.py`, `uptimeguard_agent.ps1`.
Секретів у них немає: ID і ключ передаються параметрами.

**Linux (nginx / Apache)** — від root:

```bash
curl -fsSL https://<адреса UptimeGuard>/api/agent/install.sh | sudo bash -s -- --server SRV-XXXXXX --key <API-ключ> --url https://<адреса UptimeGuard>
```

Що робить `install.sh`:

- сам визначає nginx чи Apache (або `--web nginx|apache`; власний лог — `--log ШЛЯХ`);
- додає формат `uptimeguard` (nginx `$request_time`, Apache `%{ms}T`), лише якщо його ще немає, у власний файл
  `conf.d/zz-uptimeguard-agent.conf` (Apache — `uptimeguard-agent.conf`);
- сайтам із власним `access_log` додає другий рядок з позначкою `# uptimeguard-agent`, попередньо зробивши копію в `/etc/uptimeguard/backup-*`;
- запускає `nginx -t` / `apachectl configtest`, при помилці все відкочує і зупиняється;
- за потреби встановлює `python3`, кладе агента в `/opt/uptimeguard`;
- зберігає ключ лише в `/etc/uptimeguard/agent.env` (права 600) і створює службу systemd `uptimeguard-agent`.

Повторний запуск нічого не дублює (оновлює агента й параметри). `--uninstall` прибирає службу, файли і лише свої рядки в конфігурації.

**Windows (IIS)** — PowerShell від імені адміністратора:

```powershell
& ([scriptblock]::Create((iwr -UseBasicParsing https://<адреса>/api/agent/install.ps1).Content)) -Server SRV-XXXXXX -Key <API-ключ> -Url https://<адреса>
```

`install.ps1` вмикає поле `time-taken` у логах IIS і кладе агента та `agent.json` у `C:\ProgramData\UptimeGuard` (доступ лише SYSTEM і адміністраторам).
Потім створює завдання Планувальника `UptimeGuardAgent` (від SYSTEM, при старті, з перезапуском). Видалення — `-Uninstall`.

> Адреса UptimeGuard — та, що в браузері (через nginx / тунель API доступне за `/api`, порт 8000 не потрібен).
> `:8000` лише для локальної розробки (`npm run dev` на :5173 + uvicorn на :8000).

Перевірено 14.12.2026 у WSL Ubuntu 24.04 (nginx 1.24) на лабораторному сервері SRV-85183B:

1. встановлення — агент online, логи й CPU/RAM надходять;
2. повторний запуск — контрольні суми конфігів не змінились;
3. `--uninstall` — `nginx -t` успішний, конфіги як до встановлення;
4. помилкова конфігурація — автоматичний відкат.

Формати логів: Nginx/Apache **combined** (+ час обробки в кінці рядка) та IIS **W3C**.

Перевірено 13.12.2026 на справжньому Linux — Ubuntu 24.04 (WSL2), nginx 1.24, Python 3.12: агент читав
`/var/log/nginx/access.log` (формат `uptimeguard` з `$request_time`), надсилав рядки логів (2xx / 404 / 500),
CPU і RAM з `/proc` та heartbeat; на дашборді сервер мав статус агента «онлайн».

```bash
python3 uptimeguard_agent.py --api http://<IP UptimeGuard>:8000 --server-id SRV-XXXXXX --key <ключ> --log /var/log/nginx/access.log
```

Корисні параметри: `--from-start` (надіслати весь файл), `--once` (один прохід — для cron),
`--interval 10` (період перевірки, с). Повна покрокова інструкція — у вікні «Інфо».

**CPU і RAM.** Раз на хвилину агент надсилає heartbeat із завантаженням CPU і RAM сервера, без додаткових пакетів:
на Linux — з `/proc/stat` і `/proc/meminfo`, на Windows — через WinAPI (Python) або `Get-CimInstance` (PowerShell).
Вимкнути: `--no-system` (Python) або `-NoSystem` (PowerShell).
