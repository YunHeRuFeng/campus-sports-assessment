from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.entities import Sport
from app.schemas.sports import SportOut

router = APIRouter(prefix="/sports", tags=["sports"])


@router.get("", response_model=list[SportOut])
def list_sports(db: Session = Depends(get_db)) -> list[Sport]:
    return db.query(Sport).order_by(Sport.created_at.asc()).all()
