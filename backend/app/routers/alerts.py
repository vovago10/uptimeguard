from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.models import AlertNotification, Server, User
from app.security import current_user
from app.services import mappers

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("", response_model=list[schemas.AlertOut])
def list_alerts(limit: int = Query(20, ge=1, le=200), db: Session = Depends(get_db), user: User = Depends(current_user)):
    mine = select(Server.id).where(Server.owner_id == user.id)
    q = select(AlertNotification).where(AlertNotification.server_id.in_(mine)).order_by(AlertNotification.created_at.desc(), AlertNotification.id.desc()).limit(limit)
    return [mappers.alert_out(a) for a in db.scalars(q).all()]
