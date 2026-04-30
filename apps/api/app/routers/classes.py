from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.db.database import get_db
from app.models.entities import ClassRoom, Student
from app.schemas.classes import ClassCreate, ClassOut, ClassUpdate
from app.services.defaults import get_default_teacher_id

router = APIRouter(prefix="/classes", tags=["classes"])


@router.get("", response_model=list[ClassOut])
def list_classes(db: Session = Depends(get_db)) -> list[ClassOut]:
    classes = db.query(ClassRoom).order_by(ClassRoom.created_at.desc()).all()
    return [_class_out(db, item) for item in classes]


@router.post("", response_model=ClassOut, status_code=status.HTTP_201_CREATED)
def create_class(payload: ClassCreate, db: Session = Depends(get_db)) -> ClassOut:
    class_room = ClassRoom(
        owner_user_id=get_default_teacher_id(db),
        name=payload.name,
        grade=payload.grade,
        school_year=payload.school_year,
    )
    db.add(class_room)
    db.commit()
    db.refresh(class_room)
    return _class_out(db, class_room)


@router.get("/{class_id}", response_model=ClassOut)
def get_class(class_id: str, db: Session = Depends(get_db)) -> ClassOut:
    class_room = db.get(ClassRoom, class_id)
    if class_room is None:
        raise not_found("班级不存在")
    return _class_out(db, class_room)


@router.patch("/{class_id}", response_model=ClassOut)
def update_class(
    class_id: str, payload: ClassUpdate, db: Session = Depends(get_db)
) -> ClassOut:
    class_room = db.get(ClassRoom, class_id)
    if class_room is None:
        raise not_found("班级不存在")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(class_room, field, value)
    db.commit()
    db.refresh(class_room)
    return _class_out(db, class_room)


@router.delete("/{class_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_class(class_id: str, db: Session = Depends(get_db)) -> Response:
    class_room = db.get(ClassRoom, class_id)
    if class_room is None:
        raise not_found("班级不存在")

    db.delete(class_room)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _class_out(db: Session, class_room: ClassRoom) -> ClassOut:
    student_count = db.query(Student).filter(Student.class_id == class_room.id).count()
    return ClassOut(
        id=class_room.id,
        name=class_room.name,
        grade=class_room.grade,
        school_year=class_room.school_year,
        student_count=student_count,
        created_at=class_room.created_at,
        updated_at=class_room.updated_at,
    )
