# UptimeGuard — бекенд (Python FastAPI)

REST API для фронту `frontend/` (за діаграмами компонентів і розгортання, ЛР7–8 МПІС).
Версія 0.2: кілька користувачів (JWT, ролі admin / devops), підключення будь-якого сервера
(health-check за URL + агент логів з API-ключем), ручний перегляд логів, розрахунок Uptime / MTBF / MTTR,
перевірка порогів, сповіщення.

## Структура

```
backend/
├── app/
│   ├── main.py                       «Main Program» — FastAPI, CORS, підключення роутерів, створення таблиць
│   ├── config.py                     налаштування з .env (DATABASE_URL, JWT_SECRET, health-check, Telegram)
│   ├── security.py                   bcrypt-хеші паролів, JWT-токени, залежності current_user / require_devops
│   ├── database.py                   SQLAlchemy: engine, сесія, Base
│   ├── schemas.py                    Pydantic-схеми запитів/відповідей (camelCase, як чекає фронт)
│   ├── seed.py                       демо-дані: 2 користувачі, 5 серверів, метрики, логи, інциденти
│   ├── models/
│   │   └── entities.py               User, Server, ServerConfig, ReliabilityReport, MetricPoint, Incident, AlertNotification, LogEntry
│   ├── routers/                      REST-маршрути /api/...
│   │   ├── auth.py                   реєстрація, вхід, поточний користувач
│   │   ├── servers.py                сервери користувача, підключення, API-ключ, метрики, пороги, логи
│   │   ├── reports.py                звіти надійності
│   │   ├── incidents.py
│   │   └── alerts.py
│   └── services/
│       ├── reliability_controller.py ReliabilityController — Uptime, MTBF, MTTR, SLA, формування звіту
│       ├── log_analyzer.py           LogAnalyzer (абстрактний) → AccessLogAnalyzer (Nginx / Apache), IISLogAnalyzer (W3C)
│       ├── health_checker.py         фонова HTTP-перевірка доступності серверів за URL
│       ├── alert_service.py          перевірка порогів ServerConfig → AlertNotification, Telegram Bot API
│       └── mappers.py                ORM → JSON для фронту
├── .env.example
└── requirements.txt
```

## Запуск

```powershell
cd D:\webserver\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- Swagger (усі маршрути, можна тестувати): http://localhost:8000/docs
- **PostgreSQL 17** (встановлено локально, служба `postgresql-x64-17`): база `server_reliability_db`, заповнена скриптами
  `database/schema.sql` і `database/seed.sql`. Адреса з паролем — у `backend/.env` (`DATABASE_URL=...`), цей файл не комітиться.
- Без `.env` бекенд працює з файлом SQLite `backend/uptimeguard.db` — створюється й заповнюється демо-даними сам
  (зручно, якщо PostgreSQL немає).
- Скинути демо-дані в PostgreSQL: ще раз виконати `schema.sql`, потім `seed.sql` (команди — у кореневому README).

Фронт з реальним API: у `frontend/.env` записати `VITE_USE_MOCK=false` і запустити `npm run dev`
(Vite проксіює `/api` на `http://localhost:8000`).

## Користувачі та доступ

- Демо-входи: `admin@uptimeguard.local` / `admin123` (адміністратор: SRV-WEB-01, SRV-WEB-02, SRV-LOCAL) і
  `devops@uptimeguard.local` / `devops123` (DevOps: SRV-WEB-03, SRV-WEB-04). Нові користувачі — через реєстрацію.
- Паролі зберігаються лише як bcrypt-хеші. Після входу клієнт отримує JWT (заголовок `Authorization: Bearer …`, 12 год).
- Кожен користувач бачить **лише свої** сервери (`servers.owner_id`); чужий сервер → 404.
- Змінювати пороги / SLA (`PUT /config`) може лише роль **devops** (DevOps наслідує права адміністратора) → інакше 403.
- Агент на сервері автентифікується **API-ключем сервера** (заголовок `X-API-Key`), а не паролем користувача.

## REST API

| Метод | Маршрут | Доступ | Призначення |
|---|---|---|---|
| GET | `/api/health` | усі | перевірка, що сервер живий |
| POST | `/api/auth/register` | усі | реєстрація (email, ім'я, пароль, роль) → токен |
| POST | `/api/auth/login` | усі | вхід → токен |
| GET | `/api/auth/me` | токен | поточний користувач |
| GET | `/api/servers` | токен | мої сервери зі зведенням (Uptime, latency, 4xx/5xx, CPU/RAM) |
| POST | `/api/servers/test` | токен | «Перевірити підключення»: код, latency, Server → тип, назва з домену, SSL, причина помилки |
| POST | `/api/servers` | токен | підключити сервер (назва, URL, тип, середовище, теги; `advanced` — лише devops) → ID і API-ключ |
| PATCH | `/api/servers/{id}` | власник | назва, середовище (prod/stage/dev), теги |
| POST | `/api/servers/{id}/heartbeat` | X-API-Key | агент на зв'язку (статус «агент онлайн»); необов'язково `{cpuPercent, ramPercent}` → `metric_points` з `kind = system` і перевірка порогів CPU / RAM |
| GET | `/api/servers/{id}/system?hours=24` | власник | CPU і RAM від агента для графіка |
| GET / DELETE | `/api/servers/{id}` | власник | один сервер / видалити |
| GET | `/api/servers/{id}/connection` | власник | дані для вікна «Інфо» (ID, API-ключ, URL) |
| POST | `/api/servers/{id}/rotate-key` | власник | новий API-ключ |
| GET | `/api/servers/{id}/metrics?hours=24` | власник | точки метрик |
| POST | `/api/servers/{id}/metrics` | X-API-Key / власник | агент надсилає точку метрик (JSON) → перевірка порогів |
| POST | `/api/servers/{id}/logs` | X-API-Key / власник | рядки access-логу (text/plain, до 5000) → log_entries + точка метрик |
| GET | `/api/servers/{id}/logs?from=&to=&status=5xx&q=&page=&page_size=` | власник | ручний перегляд логів |
| GET | `/api/servers/{id}/config` | власник | пороги latency / error rate, ціль SLA, канали |
| PUT | `/api/servers/{id}/config` | власник, devops | змінити пороги |
| GET | `/api/reports/{id}` | власник | останній звіт надійності |
| POST | `/api/reports/{id}?hours=720` | власник | сформувати новий звіт з інцидентів і метрик |
| GET | `/api/incidents?server_id=` | токен | інциденти моїх серверів |
| GET | `/api/alerts?limit=20` | токен | сповіщення моїх серверів |

## Підключення сервера

1. **Health-check.** Якщо при додаванні вказано URL, фонова задача (`health_checker.py`) раз на `check_interval_s`
   робить GET-запит: відповідь < 500 — сервер доступний (записується latency), помилка / timeout / 5xx — недоступний.
   Успіх — код з `expected_codes` (типово 200-399) і, якщо задано, `keyword` у відповіді. Down — лише після
   `retries_before_down` невдач поспіль; тоді відкривається CRITICAL-інцидент із причиною і йде сповіщення,
   відновлення закриває інцидент. Для https раз на 6 год перевіряється термін SSL (< 14 днів — WARNING, прострочено — CRITICAL).
2. **Агент логів** (`D:\webserver\agent`) читає access.log і надсилає нові рядки на `POST /api/servers/{id}/logs`
   з `X-API-Key`. Формати: Nginx / Apache combined (+ час обробки) та IIS W3C. Покрокова інструкція з уже
   підставленими ID і ключем — у вікні «Інфо» (ⓘ) на дашборді.

Щоб агент з іншого комп'ютера міг достукатися до бекенду: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
і дозволити порт 8000 у брандмауері Windows.

Приклад — надіслати лог вручну (PowerShell, ключ демо-сервера SRV-WEB-01):

```powershell
$log = '10.0.0.5 - - [12/Dec/2026:10:15:32 +0200] "GET / HTTP/1.1" 502 0 "-" "curl/8.0" 0.950'
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/servers/SRV-WEB-01/logs -ContentType 'text/plain' -Headers @{ 'X-API-Key' = 'demo-key-srv-web-01' } -Body $log
```

## Формули (ReliabilityController)

- Uptime = (T − T_простою) / T · 100 % (простій — CRITICAL-інциденти)
- MTBF = (T − T_простою) / кількість відмов, год
- MTTR = сума тривалостей завершених інцидентів / їх кількість, хв
- SLA дотримано, якщо Uptime ≥ ціль SLA з ServerConfig

## Що далі

Прогнозування збоїв (тренд latency / CPU на години вперед) і вікна обслуговування — наступні етапи за сценарієм S3.

## Сповіщення: Telegram і Email

Сповіщення створюються лише при зміні стану (працює → попередження → недоступний і назад), тому спаму немає.
Кожне зберігається в `alert_notifications` зі статусом: `sent` — доставлено, `failed` — помилка (причина в `error`),
`not_configured` — канал не налаштовано, `queued` — надсилається. Відправка йде у фоновому потоці.

**Telegram**
1. У Telegram відкрийте **@BotFather** → `/newbot` → придумайте назву → скопіюйте токен (`123456789:AA…`).
2. Напишіть своєму боту будь-що (наприклад `/start`) — інакше бот не зможе вам писати.
3. Дізнайтеся chat_id: відкрийте в браузері `https://api.telegram.org/bot<ТОКЕН>/getUpdates` і знайдіть `"chat":{"id":123456789`.
   Для групи — додайте бота в групу, напишіть у групі повідомлення; id групи від'ємний (`-100…`).
4. У `backend/.env`: `TELEGRAM_BOT_TOKEN=…` і (за бажанням) `TELEGRAM_CHAT_ID=…`. Перезапустіть бекенд.
5. Сторінка DevOps → «Отримувачі» → chat_id для сервера (або залиште порожнім) → «Надіслати тестове сповіщення».

**Email (Gmail)**
1. Увімкніть двоетапну перевірку в акаунті Google.
2. Створіть пароль застосунку: myaccount.google.com → «Безпека» → «Паролі застосунків» → 16 символів.
3. У `backend/.env`: `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_SECURITY=starttls`,
   `SMTP_USER=ваша@gmail.com`, `SMTP_PASSWORD=<пароль застосунку>`. Перезапустіть бекенд.
4. Отримувач — email на сторінці DevOps, інакше email власника сервера. Перевірка — кнопкою «Надіслати тестове сповіщення».

**Telegram-бот: прив'язка акаунта (рекомендовано, v0.9)**
Користувачу не треба шукати chat_id:
1. Увійти на сайт → дашборд → блок **«Сповіщення в Telegram»** → **«Підключити Telegram»**.
2. Бекенд створює одноразовий код (діє 10 хв, таблиця `telegram_link_codes`) і відкриває `https://t.me/<бот>?start=<код>`.
3. Користувач тисне **Start** — бот зберігає chat_id у `users.telegram_chat` і відповідає «Акаунт … підключено».
   Відтоді в цей чат ідуть **усі** сповіщення серверів користувача (навіть якщо на сторінці DevOps Telegram не відмічено).
**Або вхід прямо в боті (без сайту):** `/start` (або `/login`) → бот просить email → пароль. Пароль перевіряється тим самим
bcrypt, що й `/api/auth/login`; повідомлення з паролем бот одразу видаляє (`deleteMessage`) і ніде не логує.
Обмеження — 5 невдалих спроб на 15 хв для чату; діалог входу діє 5 хв, `/cancel` — скасувати. Один чат — один акаунт:
якщо чат уже прив'язаний, бот попереджає й перев'язує лише після успішного входу.

Команди бота: `/login`, `/status` — стан серверів, `/stop` або `/logout` — відключити, `/cancel`, `/help`.
Чужим (неприв'язаним) чатам бот не показує жодних даних.
Відключити можна також кнопкою «Відключити» на дашборді.

Бот отримує повідомлення через **long polling** (`getUpdates`; вебхук не підходить — бекенд за NAT, під час старту
виконується `deleteWebhook`). Polling вмикає `TELEGRAM_POLLING=true` — **лише в одному екземплярі бекенду** з цим токеном
(у нас — Docker-версія). Якщо одночасно запустити локальний uvicorn і Docker з `TELEGRAM_POLLING=true`, Telegram відповідатиме
`409 Conflict`. Тому в `backend/.env` (локально) — `false`: локальний бекенд може надсилати сповіщення, але команд не приймає.
Якщо DNS провайдера/роутера блокує `api.telegram.org` (повертає 127.0.0.2), у `docker-compose.yml` бекенду задано `dns: [1.1.1.1, 8.8.8.8]`.

Оновлення наявної БД до v0.9: `psql -U postgres -d server_reliability_db -f ..\database\migrate_v08.sql` (бекенд також створює таблицю сам).

Кому йде сповіщення: Telegram — chat_id сервера **і** чат власника, прив'язаний через бота (обидва) → якщо жодного немає, `TELEGRAM_CHAT_ID`;
Email — адреса сервера → email власника.

| Метод | Маршрут | Доступ | Призначення |
|---|---|---|---|
| GET | `/api/auth/options` | усі | чи ввімкнено реєстрацію і показ демо-логінів (ALLOW_REGISTRATION, SHOW_DEMO_LOGINS) |
| GET | `/api/servers/{id}/channels` | власник | чи налаштовано Telegram / SMTP і хто отримає сповіщення |
| POST | `/api/servers/{id}/notify-test` | власник | тестове повідомлення в увімкнені канали, результат по кожному |
| GET | `/api/auth/telegram` | увійшов | чи налаштовано бота, чи прив'язано чат, ім'я бота |
| POST | `/api/auth/telegram/link` | увійшов | одноразове посилання `t.me/<бот>?start=<код>` (10 хв) |
| DELETE | `/api/auth/telegram` | увійшов | відв'язати Telegram |

Оновлення наявної БД до v0.6:  `psql -U postgres -d server_reliability_db -f ..\database\migrate_v06.sql`

## Виявлення аномалій

Модуль `app/services/anomaly.py` (обраний задачею про рюкзак, ЛР3 СА) — статистичний детектор без сторонніх бібліотек:
для кожної нової точки latency, частки помилок, CPU і RAM рахується z-оцінка відносно останніх 30 вимірів цього сервера,
z = (x − μ) / σ. Аномалія — z ≥ чутливості (за замовчуванням 3) у двох точках поспіль. Так ловиться «незвично для цього
сервера», навіть коли поріг DevOps ще не перевищено (latency виросла з 40 до 200 мс при порозі 300 мс).

- Лише зростання вважається аномалією; на рівних даних σ береться не меншим за 5 % середнього (без хибних тривог).
- Аномальні точки не потрапляють у «норму», доки зміна не протримається 15 вимірів — тоді це новий звичний рівень.
- Сповіщення — WARNING з текстом «Аномалія: …», одне на серію (без спаму).
- `GET /metrics` і `GET /system` повертають `anomaly` / `errorAnomaly` / `cpuAnomaly` / `ramAnomaly` для позначок на графіках.
- Налаштування на сторінці DevOps: увімкнено / вимкнено і чутливість 2–6 (`server_configs.anomaly_enabled`, `anomaly_sensitivity`).

Оновлення наявної БД до v0.7:  `psql -U postgres -d server_reliability_db -f ..\database\migrate_v07.sql`
(у Docker: `docker compose exec -T db psql -U postgres -d server_reliability_db < database\migrate_v07.sql`).

## Автотести

Тести (`tests/`) перевіряють авторизацію і запис у БД: реєстрацію з bcrypt-хешем, вхід, підроблені й протерміновані
токени, ролі, ізоляцію користувачів, запис серверів, порогів, логів агента, метрик, інцидентів, звітів і каскадне видалення.
Окремо — доставка сповіщень з імітацією Telegram і SMTP (`test_notifications.py`) і детектор аномалій на синтетичних
даних (`test_anomaly.py`: сплеск виявляється, шум і рівні дані — ні, одне сповіщення на серію).
Вони працюють на тимчасовому файлі SQLite, тож робоча БД PostgreSQL не змінюється.

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
```

Оновлення наявної БД до v0.4 (індекси для incidents і alert_notifications):  `psql -U postgres -d server_reliability_db -f ..\database\migrate_v04.sql`

Оновлення до v0.5 (CPU / RAM від агента: `metric_points.kind`, пороги `max_cpu_percent` / `max_ram_percent`):  `psql -U postgres -d server_reliability_db -f ..\database\migrate_v05.sql`
