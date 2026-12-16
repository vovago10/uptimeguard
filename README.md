# UptimeGuard

Інформаційна система аналізу надійності роботи веб-сервера (курсова робота з МПІС, Володимир Рожко, РІ-31).

```
webserver/
├── frontend/                 React + Vite (JavaScript) — адаптивний клієнт
│   ├── index.html
│   ├── .env.example          VITE_USE_MOCK / VITE_API_URL (демо-режим або FastAPI)
│   ├── public/               favicon.svg (статичні файли)
│   ├── vite.config.js        проксі /api → http://localhost:8000 (FastAPI)
│   └── src/
│       ├── pages/            Landing, Login, Dashboard, DevOpsSettings, ServerReport, Logs
│       ├── auth/             AuthContext — поточний користувач, вхід / вихід (JWT у localStorage)
│       ├── components/       Navbar, Footer, Charts (SVG), Modal, ServerModals («Додати сервер», «Інфо»),
│       │                     ConnectionInfo (інструкція підключення), ProtectedRoute
│       ├── api/              client.js — запити під REST API FastAPI + демо-режим; useApi.js
│       ├── mock/             data.js — демо-дані (ті самі, що в database/seed.sql)
│       └── styles/           global.css — палітра білий / чорний / блакитний (червоний — лише помилки)
├── backend/                  Python FastAPI: app/ (main, routers, services, models), .env.example — див. backend/README.md
├── agent/                    агент логів: uptimeguard_agent.py (Linux/Windows), uptimeguard_agent.ps1 (IIS)
├── database/
│   ├── schema.sql            таблиці PostgreSQL
│   ├── migrate_v03.sql       оновлення наявної БД без втрати даних (нові поля v0.3)
│   ├── seed.sql              демо-дані
│   └── er-diagram.html       схема БД (відкрити в браузері)
├── .vscode/extensions.json   рекомендовані розширення VS Code
└── README.md
```

## Швидкий запуск

`powershell -ExecutionPolicy Bypass -File D:\webserver\start-all.ps1` запускає Docker, контейнери (http://localhost:8088),
лабораторію у WSL і тунель; `stop-all.ps1` зупиняє все без втрати бази. Покроково і типові проблеми: `ЗАПУСК_ВРУЧНУ.md`.

## Запуск через Docker Compose (як на діаграмі розгортання ЛР8)

Три контейнери: `web` (nginx: зібраний фронт + проксі `/api`) → `backend` (FastAPI, uvicorn) → `db` (PostgreSQL 17, том `pgdata`).
Потрібен **Docker Desktop** (Windows / macOS) або Docker Engine (Linux).

```powershell
copy .env.example .env      # задати POSTGRES_PASSWORD і JWT_SECRET (за бажанням — Telegram / SMTP)
docker compose up -d --build
```

- Сайт: http://localhost:8080 (демо-входи ті самі), Swagger: http://localhost:8080/docs.
- Агент логів у Docker-режимі: `--api http://<IP комп'ютера>:8080`.
- Таблиці й демо-дані створюються з `database/schema.sql` і `seed.sql` **лише при першому запуску** (порожній том).
  Повністю скинути базу: `docker compose down -v`.
- Зупинити: `docker compose down` (дані в томі `pgdata` зберігаються).
- Порт БД назовні не відкрито. Локальна розробка (uvicorn + `npm run dev`) працює як раніше, окремо від Docker.
- Перевірено 13.12.2026 (Docker Desktop 4.102, Engine 29.10.1, WSL 3.0.5): усі три контейнери `healthy`, вхід, дашборд,
  Swagger, додавання сервера, метрики й CPU/RAM від агента, дані зберігаються після перезапуску бекенду.
- Локальна PostgreSQL (порт 5432) не заважає: БД у контейнері доступна лише всередині мережі Docker.
- На цьому ноутбуці Docker Desktop стоїть у `D:\Docker\Desktop`, образи й томи — у `D:\DockerData` (на C: мало місця).
  Якщо команда `docker` не знаходиться у вже відкритому терміналі — відкрийте новий термінал.

## Тимчасове публічне посилання (Cloudflare Tunnel)

Щоб показати сайт іншим (наприклад, викладачу), поки ноутбук увімкнений:

1. У `.env` (поруч із docker-compose.yml): `ALLOW_REGISTRATION=false`, `SHOW_DEMO_LOGINS=false` — сторонні не створять
   акаунтів, а сторінка входу не показує демо-логіни. Паролі демо-акаунтів у Docker-базі змінено на випадкові —
   вони у файлі `.demo-credentials.txt` (у git не потрапляє).
2. `docker compose up -d --build`
3. `D:\Tools\cloudflared\cloudflared.exe tunnel --url http://localhost:8080` — у виводі буде посилання
   `https://….trycloudflare.com`. Воно нове при кожному запуску й працює, поки відкрите вікно тунелю, увімкнені
   ноутбук і Docker. Зупинити — закрити вікно (Ctrl+C).

Увімкнути реєстрацію назад: `ALLOW_REGISTRATION=true` (і `SHOW_DEMO_LOGINS=true`) у `.env`, потім `docker compose up -d`.

## Лабораторія: справжній сервер у WSL Ubuntu

Для реальних (не демо) даних у WSL Ubuntu працює nginx-сайт з агентом і генератором трафіку — сервер **«Ubuntu-WSL Nginx»**
у Docker-версії. Запуск / зупинка: `lab\start-lab.ps1` / `lab\stop-lab.ps1`. Деталі й керовані тести — `lab/README.md`,
результати — `docs/test-run-*.md`.

## Сповіщення в Telegram

Бот прив'язується до акаунта кнопкою **«Підключити Telegram»** на дашборді (одноразове посилання на бота, 10 хв).
Команди: `/status`, `/stop`, `/help`. Налаштування (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_POLLING` лише в одному екземплярі) —
`backend/README.md`, розділ «Сповіщення».

## Запуск фронту

Потрібен Node.js 18+.

```powershell
cd D:\webserver\frontend
npm install
npm run dev
```

Відкриється http://localhost:5173:

| Адреса | Сторінка |
|---|---|
| `/` | Лендінг |
| `/login` | Вхід і реєстрація (роль одна — DevOps-інженер; доступ обмежує власність серверів) |
| `/profile` | Налаштування профілю: фото, ім'я, зміна пароля (інші сесії завершуються); меню профілю — перемикання акаунтів |
| `/dashboard` | Дашборд: мої сервери, Uptime, latency, 4xx/5xx, графіки, сповіщення; «+ Додати сервер», ⓘ «Інфо» |
| `/logs/SRV-WEB-01` | Логи сервера: фільтри за періодом, HTTP-кодом, пошук, сторінки; ручне завантаження рядків |
| `/devops` | Налаштування DevOps: пороги, SLA, канали (для своїх серверів) |
| `/report/SRV-WEB-01` | Звіт надійності сервера: Uptime, MTBF, MTTR, інциденти |

Усі сторінки, крім лендінгу й входу, доступні тільки після входу.
Демо-входи: `admin@uptimeguard.local` / `admin123` і `devops@uptimeguard.local` / `devops123` (обидва — роль devops).

Telegram-бот: `/status` — стан серверів, `/report` — PDF-звіт надійності (кнопки: сервер → період 1 год / 24 год / 7 днів / 30 днів).
Міграції БД для наявної бази: `database/migrate_v09.sql` (ML), `database/migrate_v10.sql` (профіль, одна роль).

`frontend/.env` з `VITE_USE_MOCK=false` — робота з бекендом FastAPI (нижче); без нього фронт працює на демо-даних
(`src/mock/data.js`, ті самі демо-входи).

Автотести фронту (Vitest + Testing Library, jsdom; API замінено імітацією `fetch` у `src/test/fakeApi.js`):

```powershell
npm test
```

Перевіряють вхід і вихід, захист маршрутів і повернення на сторінку після входу, прострочений токен, ролі
(адміністратор не бачить DevOps), майстер «Додати сервер» (перевірка підключення, автоназва, збереження, помилки),
фільтр логів за HTTP-кодом, CPU/RAM і позначки аномалій на графіках дашборду.
Окремо (`ui.test.jsx`) — KPI-картки, підтвердження видалення сервера з toast-повідомленням і підказки графіків при наведенні.

Інтерфейс v0.8: картки KPI (онлайн, Uptime, latency, аномалії, сповіщення), підказки на графіках, toast-повідомлення,
підтвердження небезпечних дій у вікні, скелетони завантаження, липкі заголовки таблиць, видимий фокус з клавіатури.

## Підключення свого сервера

Найпростіше: майстер «Додати сервер» → крок 3 → **«Швидке встановлення»** — один рядок для Linux (`curl … | sudo bash`) або Windows (PowerShell). Деталі — `agent/README.md`.

1. Дашборд → **+ Додати сервер** — майстер у 3 кроки: лише адреса → **«Перевірити підключення»** (назва й тип визначаються самі,
   видно код, час відгуку, SSL) → логи (необов'язково). DevOps має ще «Розширені налаштування»: очікувані коди, ключове слово,
   тайм-аут, N невдач до Down, пороги й SLA.
2. Система видає **ID сервера і API-ключ** і відразу показує інструкцію. Пізніше її можна відкрити кнопкою **ⓘ** у рядку сервера.
3. Health-check за URL починається сам; для помилок 4xx/5xx і сторінки «Логи» встановіть агент з папки `agent/`
   (команди з уже підставленими ID і ключем — у вікні ⓘ). Детальніше — `agent/README.md`.

## База даних (PostgreSQL)

```powershell
psql -U postgres -c "CREATE DATABASE server_reliability_db"
psql -U postgres -d server_reliability_db -f D:\webserver\database\schema.sql
psql -U postgres -d server_reliability_db -f D:\webserver\database\seed.sql
```

Необов'язково — демо-аномалія і CPU/RAM для SRV-WEB-03 (для скрінів і показу): `psql … -f D:\webserver\database\demo_anomaly.sql`.

Скрипт — стандартний SQL; для MySQL достатньо замінити `GENERATED ALWAYS AS IDENTITY` → `AUTO_INCREMENT`, `TIMESTAMPTZ` → `DATETIME`.

## Запуск бекенду (FastAPI)

```powershell
cd D:\webserver\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Swagger: http://localhost:8000/docs. БД — PostgreSQL `server_reliability_db` (адреса в `backend/.env`); без `.env` — SQLite-файл з демо-даними.
Маршрути й структура — у `backend/README.md`.
