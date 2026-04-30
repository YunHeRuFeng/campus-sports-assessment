from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApiException, not_found
from app.db.database import get_db
from app.models.entities import AnalysisResult, AssessmentSession, ClassRoom, Sport, Student
from app.schemas.students import (
    StudentBrief,
    StudentCreate,
    StudentHistoryOut,
    StudentHistoryRecord,
    StudentOut,
    StudentUpdate,
)

router = APIRouter(tags=["students"])


@router.get("/classes/{class_id}/students", response_model=list[StudentOut])
def list_students(class_id: str, db: Session = Depends(get_db)) -> list[StudentOut]:
    _require_class(db, class_id)
    students = (
        db.query(Student)
        .filter(Student.class_id == class_id)
        .order_by(Student.student_no.asc(), Student.created_at.desc())
        .all()
    )
    return [_student_out(db, student) for student in students]


@router.post(
    "/classes/{class_id}/students",
    response_model=StudentOut,
    status_code=status.HTTP_201_CREATED,
)
def create_student(
    class_id: str, payload: StudentCreate, db: Session = Depends(get_db)
) -> StudentOut:
    _require_class(db, class_id)
    student = Student(class_id=class_id, **payload.model_dump())
    db.add(student)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiException("VALIDATION_ERROR", "同一班级内学号不能重复") from exc
    db.refresh(student)
    return _student_out(db, student)


@router.get("/students/{student_id}", response_model=StudentOut)
def get_student(student_id: str, db: Session = Depends(get_db)) -> StudentOut:
    student = db.get(Student, student_id)
    if student is None:
        raise not_found("学生不存在")
    return _student_out(db, student)


@router.patch("/students/{student_id}", response_model=StudentOut)
def update_student(
    student_id: str, payload: StudentUpdate, db: Session = Depends(get_db)
) -> StudentOut:
    student = db.get(Student, student_id)
    if student is None:
        raise not_found("学生不存在")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(student, field, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiException("VALIDATION_ERROR", "同一班级内学号不能重复") from exc
    db.refresh(student)
    return _student_out(db, student)


@router.delete("/students/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_student(student_id: str, db: Session = Depends(get_db)) -> Response:
    student = db.get(Student, student_id)
    if student is None:
        raise not_found("学生不存在")
    db.delete(student)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/students/{student_id}/history", response_model=StudentHistoryOut)
def student_history(student_id: str, db: Session = Depends(get_db)) -> StudentHistoryOut:
    student = db.get(Student, student_id)
    if student is None:
        raise not_found("学生不存在")

    rows = (
        db.query(AnalysisResult, AssessmentSession, Sport)
        .join(AssessmentSession, AnalysisResult.session_id == AssessmentSession.id)
        .join(Sport, AssessmentSession.sport_id == Sport.id)
        .filter(AssessmentSession.student_id == student.id)
        .order_by(AnalysisResult.created_at.desc())
        .all()
    )
    return StudentHistoryOut(
        student=StudentBrief(id=student.id, student_no=student.student_no, name=student.name),
        records=[
            StudentHistoryRecord(
                result_id=result.id,
                session_id=session.id,
                sport_name=sport.name,
                created_at=result.created_at,
                total_score=result.total_score,
                grade=result.grade,
                summary=result.summary,
            )
            for result, session, sport in rows
        ],
    )


def _require_class(db: Session, class_id: str) -> ClassRoom:
    class_room = db.get(ClassRoom, class_id)
    if class_room is None:
        raise not_found("班级不存在")
    return class_room


def _student_out(db: Session, student: Student) -> StudentOut:
    latest = (
        db.query(AnalysisResult)
        .join(AssessmentSession, AnalysisResult.session_id == AssessmentSession.id)
        .filter(AssessmentSession.student_id == student.id)
        .order_by(AnalysisResult.created_at.desc())
        .first()
    )
    return StudentOut(
        id=student.id,
        class_id=student.class_id,
        student_no=student.student_no,
        name=student.name,
        gender=student.gender,
        height_cm=student.height_cm,
        weight_kg=student.weight_kg,
        notes=student.notes,
        latest_score=latest.total_score if latest else None,
        latest_grade=latest.grade if latest else None,
        created_at=student.created_at,
        updated_at=student.updated_at,
    )
