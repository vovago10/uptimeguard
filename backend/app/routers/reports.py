from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.models import User
from app.routers.servers import get_owned_server
from app.security import current_user
from app.services import mappers
from app.services.reliability_controller import ReliabilityController

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/{server_id}", response_model=schemas.ReportOut)
def get_report(server_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_owned_server(db, server_id, user)
    report = mappers.latest_report(db, server_id) or ReliabilityController(db).generate_report(server_id)
    return mappers.report_out(db, report)


@router.post("/{server_id}", response_model=schemas.ReportOut, status_code=201)
def create_report(server_id: str, hours: int = Query(720, ge=1, le=8760), db: Session = Depends(get_db),
                  user: User = Depends(current_user)):
    get_owned_server(db, server_id, user)
    return mappers.report_out(db, ReliabilityController(db).generate_report(server_id, hours, user.id))
