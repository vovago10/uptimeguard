from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

router = APIRouter(prefix="/api/agent", tags=["agent"])

FILES = {"install.sh", "install.ps1", "uptimeguard_agent.py", "uptimeguard_agent.ps1"}
_HERE = Path(__file__).resolve()
CANDIDATES = [_HERE.parents[2] / "agent", _HERE.parents[3] / "agent"]


def agent_dir() -> Path:
    for d in CANDIDATES:
        if (d / "install.sh").is_file():
            return d
    raise HTTPException(503, "Файли агента не знайдено на сервері")


@router.get("/{name}", response_class=PlainTextResponse, summary="Скрипт встановлення або агент")
def get_file(name: str):
    if name not in FILES:
        raise HTTPException(404, "Немає такого файлу")
    text = (agent_dir() / name).read_text(encoding="utf-8-sig")
    if name.endswith(".sh") or name.endswith(".py"):
        text = text.replace("\r\n", "\n")
    return PlainTextResponse(text, media_type="text/plain; charset=utf-8",
                             headers={"Cache-Control": "no-cache"})
