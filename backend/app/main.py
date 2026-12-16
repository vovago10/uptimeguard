import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401
from app.config import settings
from app.database import Base, engine
from app.routers import agent, alerts, auth, incidents, ml, reports, servers
from app.seed import seed_if_empty
from app.services import health_checker, notifier, telegram_bot
from app.services.ml import worker as ml_worker


_handler = logging.StreamHandler()
_handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
logging.getLogger("uptimeguard").setLevel(logging.INFO)
logging.getLogger("uptimeguard").addHandler(_handler)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    if settings.seed_demo_data:
        seed_if_empty()
    tasks = []
    if settings.health_check_enabled:
        tasks.append(asyncio.create_task(health_checker.run_forever()))
    if settings.ml_enabled:
        tasks.append(asyncio.create_task(ml_worker.run_forever()))
    if settings.telegram_polling and notifier.telegram_configured():
        tasks.append(asyncio.create_task(telegram_bot.run_forever()))
    yield
    for task in tasks:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    title="UptimeGuard API",
    description="ІС аналізу надійності роботи веб-сервера: метрики, пороги, звіти надійності, сповіщення.",
    version="0.2.0",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, servers.router, reports.router, incidents.router, alerts.router, agent.router, ml.router):
    app.include_router(r)


@app.get("/api/health", tags=["health"])
def health():
    return {"status": "ok"}
