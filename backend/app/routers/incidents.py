from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.models import Incident, Server, User
from app.security import current_user
from app.services import mappers

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


@router.get("", response_model=list[schemas.IncidentOut])
def list_incidents(server_id: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    mine = select(Server.id).where(Server.owner_id == user.id)
    q = select(Incident).where(Incident.server_id.in_(mine)).order_by(Incident.started_at.desc())
    if server_id:
        q = q.where(Incident.server_id == server_id)
    return [mappers.incident_out(i) for i in db.scalars(q).all()]
